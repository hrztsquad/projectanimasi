"""Bring a voiceover into a project: trim the silence around it, time every script word, and write
the two files shot.html reads.

    python voice_in.py <audio> [<audio2> ...] <project> [--target 30] [--keep-silence] [--use-transcript]

  <audio>            the user's recording or ElevenLabs download (mp3, wav, m4a, ogg, flac, even mp4).
                     Several files (recorded line by line) are joined in order with a short pause.
  --target S         the length the script was written for; warns when the voice is far off.
  --keep-silence     don't trim leading/trailing silence (the speech itself is never edited).
  --lead/--tail S    silence kept before the first / after the last word (default 0.25 / 0.45).
  --use-transcript   the speaker changed the wording: rebuild script.txt from what was actually said
                     (the old one is kept as script.orig.txt). Also used automatically when there is no script.txt.

Reads   <project>/script.txt     one caption line per line (blank lines and lines starting with # are skipped)
Writes  <project>/build/voice.mp3    mono 44.1 kHz
        <project>/build/words.json   {"lines": [...], "words": [{"w", "t0", "t1"}, ...], "source", "matched", "duration"}
        one "words" entry per whitespace-separated token of the lines, in order (shot.html relies on that).

Timing comes from the offline Parakeet speech model (sherpa-onnx, ~/models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8,
installed by setup). Without it, word times are estimated from the speech envelope (good enough for line cuts,
loose for single words). Exit code 3 = the audio does not match the script.
"""
import argparse, difflib, json, math, os, pathlib, re, subprocess, sys
import numpy as np

SR = 16000
HOP = 0.01
MODEL_NAME = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"


# ---------------------------------------------------------------- text helpers
def norm(w):
    w = w.lower().replace("’", "'").replace("‘", "'")
    w = re.sub(r"[^a-z0-9']+", "", w)
    return w.strip("'")


def syllables(w):
    w = norm(w)
    if not w: return 0.5
    if w.isdigit(): return max(1, len(w) * 1.5)
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and n > 1 and not w.endswith("le"): n -= 1
    return max(1, n)


def read_script(proj):
    p = proj / "script.txt"
    if not p.exists(): return None
    lines = []
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"): continue
        lines.append(re.sub(r"\s+", " ", s))
    return lines or None


# ---------------------------------------------------------------- audio helpers
def load_audio(path, sr=SR):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0: raise SystemExit(f"ffmpeg could not read {path}:\n{r.stderr.decode(errors='replace')[:400]}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def runs(mask):
    """[(start, end)) index pairs of True runs."""
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]: j += 1
            out.append((i, j)); i = j
        else: i += 1
    return out


def speech_mask(x, sr=SR):
    n = int(sr * HOP); m = len(x) // n
    if m == 0: return np.zeros(0, bool)
    e = np.sqrt(np.mean(x[:m * n].reshape(m, n) ** 2, axis=1) + 1e-12); db = 20 * np.log10(e)
    ref = np.percentile(db, 95); thr = max(ref - 30, np.percentile(db, 10) + 6)
    on = db > thr
    r = runs(on)
    merged = []
    for a, b in r:   # close gaps shorter than 120 ms
        if merged and a - merged[-1][1] <= 12: merged[-1] = (merged[-1][0], b)
        else: merged.append((a, b))
    on[:] = False
    for a, b in merged:
        if b - a >= 6: on[a:b] = True   # drop clicks shorter than 60 ms
    return on


def speech_bounds(path, lead, tail):
    x = load_audio(path); L = len(x) / SR
    r = runs(speech_mask(x))
    if not r: raise SystemExit(f"no speech found in {path}")
    s0, s1 = r[0][0] * HOP, r[-1][1] * HOP
    return max(0.0, s0 - lead), min(L, s1 + tail), L, s0, s1


def build_voice(files, out, lead, tail, keep, gap=0.35):
    """Trim each file to its speech (+lead/tail), join them with `gap` s of silence, write mono 44.1 kHz mp3."""
    args, fc, labels = ["ffmpeg", "-y", "-v", "error"], [], []
    for k, f in enumerate(files):
        a, b, L, s0, s1 = (0.0, None, None, None, None) if keep else speech_bounds(f, lead, tail)
        args += ["-i", str(f)]
        trim = f"atrim=start={a:.3f}" + (f":end={b:.3f}" if b else "") + ",asetpts=PTS-STARTPTS"
        pad = f",apad=pad_dur={gap}" if k < len(files) - 1 else ""
        fc.append(f"[{k}:a]aformat=sample_rates=44100:channel_layouts=mono,{trim},afade=t=in:d=0.008{pad}[a{k}]")
        labels.append(f"[a{k}]")
        if not keep: print(f"  {pathlib.Path(f).name}: speech {s0:.2f}-{s1:.2f} s of {L:.2f} s, kept {a:.2f}-{b:.2f}")
    fc.append("".join(labels) + f"concat=n={len(files)}:v=0:a=1[out]")
    r = subprocess.run(args + ["-filter_complex", ";".join(fc), "-map", "[out]", "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k", str(out)], capture_output=True)
    if r.returncode != 0: raise SystemExit("ffmpeg failed:\n" + r.stderr.decode(errors="replace")[:600])


# ---------------------------------------------------------------- speech recognition (word times)
def find_model():
    here = pathlib.Path(__file__).resolve().parent.parent
    for c in [os.environ.get("R3D_ASR_MODEL", ""), os.environ.get("RM_ASR", ""), str(pathlib.Path.home() / "models" / MODEL_NAME), str(here / "models" / MODEL_NAME)]:
        if c and os.path.exists(os.path.join(c, "encoder.int8.onnx")): return c
    return None


def asr_words(x, model):
    """[(text, t0, t1)] from Parakeet, decoded in <= 24 s chunks cut inside pauses."""
    import sherpa_onnx
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"{model}/encoder.int8.onnx", decoder=f"{model}/decoder.int8.onnx",
                                                        joiner=f"{model}/joiner.int8.onnx", tokens=f"{model}/tokens.txt",
                                                        num_threads=max(1, min(8, os.cpu_count() or 2)), model_type="nemo_transducer")
    on = speech_mask(x); L = len(x) / SR; cuts = [0.0]; t = 0.0
    while L - t > 24:
        lo, hi = int((t + 14) / HOP), int(min(t + 24, L) / HOP)
        pauses = runs(~on[lo:hi])
        if pauses: a, b = max(pauses, key=lambda p: p[1] - p[0]); c = (lo + (a + b) / 2) * HOP
        else: c = t + 20
        cuts.append(c); t = c
    cuts.append(L)
    words = []
    for a, b in zip(cuts, cuts[1:]):
        st = rec.create_stream(); st.accept_waveform(SR, x[int(a * SR):int(b * SR)]); rec.decode_stream(st); r = st.result
        durs = list(getattr(r, "durations", None) or [])
        cur = None
        for k, (tok, ts) in enumerate(zip(r.tokens, r.timestamps)):
            d = durs[k] if k < len(durs) else 0.08
            piece = tok.replace("▁", " ")
            new = piece.startswith(" ") or cur is None
            piece = piece.strip()
            if not piece: continue
            if new:
                if not norm(piece): continue         # stray punctuation token
                cur = [piece, a + ts, a + ts + d]; words.append(cur)
            else:
                cur[0] += piece
                if norm(piece): cur[2] = max(cur[2], a + ts + d)
    # Parakeet stamps land ~45 ms after the true word onset (measured against TTS word boundaries)
    return [(w, round(max(0.0, t0 - 0.045), 3), round(t1 - 0.03, 3)) for w, t0, t1 in words]


# ---------------------------------------------------------------- script <-> spoken alignment
def align_tokens(tokens, spoken, speech_start=0.0):
    """Edit-distance alignment of script tokens to spoken words [(text, t0, t1)].
    Returns (times [(t0, t1)] one per token, exact-match ratio, found ratio)."""
    A = [norm(w) for w in tokens]; B = [norm(w) for w, _, _ in spoken]
    n, m = len(A), len(B)
    cache = {}
    def sim(a, b):
        if a == b: return 1.0 if a else 0.0
        if not a or not b: return 0.0
        k = (a, b)
        if k not in cache: cache[k] = difflib.SequenceMatcher(None, a, b).ratio()
        return cache[k]
    D = np.zeros((n + 1, m + 1)); P = np.zeros((n + 1, m + 1), np.int8)
    D[1:, 0] = np.arange(1, n + 1); P[1:, 0] = 1; D[0, 1:] = np.arange(1, m + 1); P[0, 1:] = 2
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c0 = D[i - 1, j - 1] + 1.6 * (1 - sim(A[i - 1], B[j - 1])); c1 = D[i - 1, j] + 1; c2 = D[i, j - 1] + 1
            if c0 <= c1 and c0 <= c2: D[i, j] = c0; P[i, j] = 0
            elif c1 <= c2: D[i, j] = c1; P[i, j] = 1
            else: D[i, j] = c2; P[i, j] = 2
    mp = [-1] * n; i, j = n, m
    while i > 0 or j > 0:
        k = P[i, j]
        if i > 0 and j > 0 and k == 0:
            if sim(A[i - 1], B[j - 1]) >= 0.34: mp[i - 1] = j - 1
            i -= 1; j -= 1
        elif i > 0 and (k == 1 or j == 0): i -= 1
        else: j -= 1
    exact = sum(1 for i in range(n) if mp[i] >= 0 and A[i] == B[mp[i]] and A[i])
    found = sum(1 for i in range(n) if mp[i] >= 0)
    real = max(1, sum(1 for a in A if a))
    t0 = [spoken[mp[i]][1] if mp[i] >= 0 else None for i in range(n)]
    t1 = [spoken[mp[i]][2] if mp[i] >= 0 else None for i in range(n)]
    # a script word spoken as two (micro + waves): stretch its end over the unmatched spoken words that follow
    known = [i for i in range(n) if mp[i] >= 0]
    for a, b in zip(known, known[1:]):
        if b == a + 1 and mp[b] > mp[a] + 1: t1[a] = spoken[mp[b] - 1][2]
    if known and mp[known[-1]] < m - 1 and known[-1] == n - 1: t1[known[-1]] = spoken[-1][2]
    _fill(tokens, t0, t1, speech_start, spoken[-1][2] if spoken else None)
    return list(zip(t0, t1)), exact / real, found / real


def _fill(tokens, t0, t1, start, end):
    """Interpolate missing times by syllables, then make everything monotonic."""
    n = len(tokens); syl = [syllables(w) for w in tokens]
    i = 0
    while i < n:
        if t0[i] is not None: i += 1; continue
        j = i
        while j < n and t0[j] is None: j += 1
        ta = t1[i - 1] if i > 0 else start
        if j < n: tb = t0[j]
        else: tb = ta + 0.24 * sum(syl[i:j]) + 0.05
        if i == 0 and j < n: ta = max(start, tb - 0.26 * sum(syl[i:j]) - 0.05)
        tot = sum(syl[i:j]); acc = 0.0
        for k in range(i, j):
            a = ta + (tb - ta) * acc / tot; acc += syl[k]; b = ta + (tb - ta) * acc / tot
            t0[k], t1[k] = a, b
        i = j
    for k in range(n):
        if k: t0[k] = max(t0[k], t0[k - 1])
        t1[k] = max(t1[k], t0[k] + 0.05)
        if end is not None: t1[k] = min(t1[k], max(end, t0[k] + 0.05))
    for k in range(n - 1):
        if t0[k + 1] > t0[k]: t1[k] = min(t1[k], t0[k + 1] + 0.02)


def estimate_times(lines, x):
    """No speech model. Lines are read with a pause between them, so: put each line break into a real pause
    (the pause nearest to where the syllable count expects it, in order), then spread each line's words over
    its speaking frames by syllables. Line cuts land well; single words are approximate."""
    on = speech_mask(x); r = runs(on)
    if not r: raise SystemExit("no speech found")
    frames = np.where(on)[0]
    pauses = [(b0 * HOP, a1 * HOP) for (_, b0), (a1, _) in zip(r, r[1:]) if (a1 - b0) * HOP >= 0.15]
    lsyl = [sum(syllables(w) for w in ln.split()) for ln in lines]; tot = sum(lsyl)
    cum = np.cumsum(lsyl)[:-1] / tot
    expected = [frames[min(len(frames) - 1, int(c * len(frames)))] * HOP for c in cum]
    K, P, PEN = len(expected), len(pauses), 0.8
    memo = {}
    def best(k, j):   # min cost to place boundaries k.. using pauses j..; returns (cost, choices)
        if k == K: return 0.0, []
        if (k, j) in memo: return memo[(k, j)]
        c, ch = best(k + 1, j); res = (c + PEN, [None] + ch)
        for q in range(j, P):
            mid = (pauses[q][0] + pauses[q][1]) / 2; cost = abs(mid - expected[k])
            if cost > 4.0 and mid > expected[k]: break
            c, ch = best(k + 1, q + 1)
            if cost + c < res[0]: res = (cost + c, [q] + ch)
        memo[(k, j)] = res; return res
    _, choice = best(0, 0)
    spans, start = [], r[0][0] * HOP
    for k in range(K):
        if choice[k] is not None: end, nxt = pauses[choice[k]]
        else: end = nxt = max(start + 0.3, expected[k])
        spans.append((start, end)); start = nxt
    spans.append((start, r[-1][1] * HOP))
    t0, t1 = [], []
    for ln, (a, b) in zip(lines, spans):
        toks = ln.split(); fr = frames[(frames * HOP >= a - 1e-6) & (frames * HOP <= b + 1e-6)]
        if not len(fr): fr = np.arange(int(a / HOP), max(int(a / HOP) + 1, int(b / HOP)))
        syl = np.cumsum([0] + [syllables(w) for w in toks]); s = syl[-1]
        for k in range(len(toks)):
            ta = fr[min(len(fr) - 1, int(syl[k] / s * len(fr)))] * HOP
            tb = fr[min(len(fr) - 1, max(0, int(syl[k + 1] / s * len(fr)) - 1))] * HOP + HOP
            t0.append(ta); t1.append(max(tb, ta + 0.05))
    return list(zip(t0, t1))


def transcript_lines(spoken, max_words=16):
    """Caption lines from recognised words: break at sentence ends, and at commas in long sentences."""
    lines, cur = [], []
    for w, _, _ in spoken:
        cur.append(w)
        end = w.endswith((".", "?", "!"))
        if end or (len(cur) >= max_words and w.endswith((",", ";", ":"))) or len(cur) >= max_words + 6:
            lines.append(" ".join(cur)); cur = []
    if cur: lines.append(" ".join(cur))
    return lines


# ---------------------------------------------------------------- output
def write_words(proj, lines, times, source, matched, duration):
    tokens = [w for ln in lines for w in ln.split()]
    assert len(tokens) == len(times)
    words = [{"w": w, "t0": round(float(a), 3), "t1": round(float(b), 3)} for w, (a, b) in zip(tokens, times)]
    out = proj / "build" / "words.json"
    out.write_text(json.dumps({"lines": lines, "words": words, "source": source, "matched": round(matched, 3), "duration": round(duration, 3)}, indent=1), encoding="utf-8")
    return words


def report(lines, words, duration, target=None, voice_offset=0.4):
    print(f"\n{'line':>4} {'start':>6} {'end':>6}  words  text")
    k = 0
    for i, ln in enumerate(lines):
        nw = len(ln.split()); w = words[k:k + nw]; k += nw
        print(f"{i:>4} {w[0]['t0']:6.2f} {w[-1]['t1']:6.2f}  {nw:5d}  {ln[:70]}{'...' if len(ln) > 70 else ''}")
    speech = words[-1]["t1"]
    video = math.ceil((voice_offset + speech + 1.2) * 2) / 2
    print(f"\nvoice file {duration:.2f} s, last word ends {speech:.2f} s -> video length about {video:.1f} s (voice starts at {voice_offset} s)")
    if target:
        off = (video - target) / target
        if abs(off) > 0.12: print(f"NOTE: that is {off * 100:+.0f}% from the {target:g} s target. The video follows the voice; mention it to the user.")
    return video


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", help="audio file(s) then the project folder")
    ap.add_argument("--target", type=float)
    ap.add_argument("--keep-silence", action="store_true")
    ap.add_argument("--lead", type=float, default=0.25)
    ap.add_argument("--tail", type=float, default=0.45)
    ap.add_argument("--use-transcript", action="store_true")
    ap.add_argument("--voice-offset", type=float, default=0.4)
    a = ap.parse_args()
    if len(a.paths) < 2: ap.error("give the audio file(s) and then the project folder")
    *files, proj = a.paths
    proj = pathlib.Path(proj).resolve(); files = [pathlib.Path(f).resolve() for f in files]
    for f in files:
        if not f.exists(): raise SystemExit(f"audio file not found: {f}")
    (proj / "build").mkdir(parents=True, exist_ok=True)
    voice = proj / "build" / "voice.mp3"

    print("voice ->", voice)
    build_voice(files, voice, a.lead, a.tail, a.keep_silence)
    x = load_audio(voice); duration = len(x) / SR
    r = runs(speech_mask(x)); speech_start = r[0][0] * HOP if r else 0.0

    lines = read_script(proj)
    model = None if os.environ.get("R3D_NO_ASR") else find_model()
    spoken = None
    if model:
        print(f"timing words with {pathlib.Path(model).name} ...")
        spoken = asr_words(x, model)
        print(f"heard {len(spoken)} words: \"{' '.join(w for w, _, _ in spoken)[:160]}{'...' if len(spoken) > 25 else ''}\"")
    else:
        print("speech model not found (run the skill's setup): estimating word times from the speech envelope")

    if spoken and (a.use_transcript or lines is None):
        if lines is not None:
            (proj / "script.orig.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            print("kept the old script as script.orig.txt")
        lines = transcript_lines(spoken)
        (proj / "script.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"script.txt rebuilt from the recording ({len(lines)} lines) - check the spelling of names and numbers")
        times = [(t0, t1) for _, t0, t1 in spoken]
        words = write_words(proj, lines, times, "parakeet-transcript", 1.0, duration)
        report(lines, words, duration, a.target, a.voice_offset)
        return
    if lines is None:
        raise SystemExit("no script.txt in the project and no speech model to transcribe with: save the script first")

    tokens = [w for ln in lines for w in ln.split()]
    if spoken:
        times, exact, found = align_tokens(tokens, spoken, speech_start)
        source = "parakeet"
        print(f"aligned {len(tokens)} script words: {exact * 100:.0f}% exact, {found * 100:.0f}% found")
        if found < 0.35:
            print("almost nothing matched: falling back to the envelope estimate")
            spoken = None
    if not spoken:
        times = estimate_times(lines, x)
        exact = found = 0.0; source = "estimate"
    words = write_words(proj, lines, times, source, found, duration)
    print("words ->", proj / "build" / "words.json")
    report(lines, words, duration, a.target, a.voice_offset)
    if source == "parakeet" and found < 0.6:
        print("\nWARNING: less than 60% of the script was found in this recording. Either it is the wrong file or the "
              "wording changed. Ask the user, or rerun with --use-transcript to take the words from the recording.")
        sys.exit(3)
    if source == "parakeet" and exact < 0.8:
        print("\nNOTE: some words differ from script.txt (ad-libs or recognition errors). Captions use the script's words; "
              "if the speaker reworded lines, rerun with --use-transcript.")


if __name__ == "__main__":
    main()
