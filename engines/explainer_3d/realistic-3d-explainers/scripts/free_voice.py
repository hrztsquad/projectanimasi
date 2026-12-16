"""Free voiceover (no account, no key) with Microsoft Edge neural text-to-speech, for when the user
doesn't want to record or use ElevenLabs. Reads script.txt, writes the same files as voice_in.py.

    python free_voice.py <project> [--voice en-US-AndrewNeural] [--rate +0%] [--target 30]
    python free_voice.py --list [en-]          list voices (optionally filtered by locale prefix)

Good narrators: en-US-AndrewNeural (warm, default), en-US-BrianNeural, en-US-AvaNeural, en-US-EmmaNeural,
en-GB-RyanNeural, en-GB-SoniaNeural, en-AU-WilliamNeural. --rate +7% tightens a script that runs long.
Needs internet and `pip install edge-tts`.
"""
import argparse, asyncio, pathlib, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import voice_in


async def synth(text, voice, rate, out):
    import edge_tts
    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    words, audio = [], bytearray()
    async for ch in com.stream():
        if ch["type"] == "audio": audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            t0 = ch["offset"] / 1e7
            words.append((ch["text"], round(t0, 3), round(t0 + ch["duration"] / 1e7, 3)))
    out.write_bytes(bytes(audio))
    return words


async def list_voices(prefix):
    import edge_tts
    for v in sorted(await edge_tts.list_voices(), key=lambda v: v["ShortName"]):
        if v["ShortName"].startswith(prefix): print(f"{v['ShortName']:32s} {v['Gender']:7s} {', '.join(v.get('VoiceTag', {}).get('VoicePersonalities', []))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", nargs="?")
    ap.add_argument("--voice", default="en-US-AndrewNeural")
    ap.add_argument("--rate", default="+0%")
    ap.add_argument("--target", type=float)
    ap.add_argument("--list", nargs="?", const="en-", metavar="PREFIX")
    a = ap.parse_args()
    if a.list is not None: return asyncio.run(list_voices(a.list))
    if not a.project: ap.error("give the project folder")
    proj = pathlib.Path(a.project).resolve(); (proj / "build").mkdir(parents=True, exist_ok=True)
    lines = voice_in.read_script(proj)
    if not lines: raise SystemExit(f"no script.txt in {proj}")
    raw = proj / "build" / "voice_tts.mp3"
    spoken = asyncio.run(synth(" ".join(lines), a.voice, a.rate, raw))
    if not spoken: raise SystemExit("the TTS service returned no word timings (check the internet connection and the voice name)")
    # re-encode to the same format as uploaded voices (mono 44.1 kHz), no trimming: TTS has clean edges
    voice = proj / "build" / "voice.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "192k", str(voice)], check=True)
    raw.unlink()
    duration = len(voice_in.load_audio(voice)) / voice_in.SR
    tokens = [w for ln in lines for w in ln.split()]
    times, exact, found = voice_in.align_tokens(tokens, spoken, spoken[0][1])
    words = voice_in.write_words(proj, lines, times, f"edge-tts:{a.voice}:{a.rate}", found, duration)
    print(f"voice -> {voice}\nwords -> {proj / 'build' / 'words.json'}  ({len(tokens)} words, {exact * 100:.0f}% exact)")
    voice_in.report(lines, words, duration, a.target)


if __name__ == "__main__":
    main()
