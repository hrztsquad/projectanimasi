"""Check a voiceover script before handing it to the user: length per line, estimated duration, and
things that trip up readers, TTS and captions.

    python check_script.py <project or script.txt> [--target 30] [--wps 2.6]

Estimated at 2.6 words/s (a calm narrator, ElevenLabs at speed 1.0, or a person reading). A 0.4 s lead-in
and ~1.2 s tail are added to give the video length.
"""
import argparse, pathlib, re, sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--target", type=float)
    ap.add_argument("--wps", type=float, default=2.6)
    a = ap.parse_args()
    p = pathlib.Path(a.path)
    if p.is_dir(): p = p / "script.txt"
    if not p.exists(): raise SystemExit(f"not found: {p}")
    lines = [re.sub(r"\s+", " ", l.strip()) for l in p.read_text(encoding="utf-8-sig").splitlines() if l.strip() and not l.strip().startswith("#")]
    total_w, t, notes = 0, 0.0, []
    print(f"{'#':>2} {'words':>5} {'~sec':>5} {'at':>6}  line")
    for i, ln in enumerate(lines):
        n = len(ln.split()); sec = n / a.wps + 0.3; total_w += n
        print(f"{i:>2} {n:5d} {sec:5.1f} {t + 0.4:6.1f}  {ln}")
        t += sec
        if n > 22: notes.append(f"line {i}: {n} words - split it (one line = one caption group, ideally one or two shots)")
        if n < 3 and i not in (0, len(lines) - 1): notes.append(f"line {i}: very short - merge it unless it is a deliberate punch")
        if re.search(r"\d", ln): notes.append(f"line {i}: digits ('{' '.join(re.findall(r'[^ ]*\d[^ ]*', ln))}') - write numbers the way they are said")
        if re.search(r"[\[\]{}<>*_#/|~]", ln): notes.append(f"line {i}: brackets or symbols - the spoken text must be plain words")
        if re.search(r"—|--", ln): notes.append(f"line {i}: dash - use a comma or a full stop (TTS and captions handle them better)")
        if re.search(r"\b(e\.g|i\.e|etc|vs)\b", ln, re.I): notes.append(f"line {i}: abbreviation - write it out")
    video = 0.4 + t + 1.2
    tts = 0.4 + total_w / 3.2 + 0.3 * len(lines) + 1.2
    print(f"\n{len(lines)} lines, {total_w} words, speech about {t:.1f} s -> video about {video:.1f} s "
          f"(read by a person or ElevenLabs at speed 1.0; the free Edge voice reads faster: about {tts:.0f} s)")
    if a.target:
        lo, hi = a.target * 0.92, a.target * 1.06
        if video < lo: notes.append(f"about {a.target - video:.0f} s short of the {a.target:g} s target: add about {int((a.target - video) * a.wps)} words")
        elif video > hi: notes.append(f"about {video - a.target:.0f} s over the {a.target:g} s target: cut about {int((video - a.target) * a.wps)} words")
        else: print(f"on target ({a.target:g} s)")
    if lines and not lines[0].rstrip().endswith(("?", "!", ".")): notes.append("line 0: the hook should be a complete sentence")
    for n in notes: print("- " + n)
    sys.exit(0)


if __name__ == "__main__":
    main()
