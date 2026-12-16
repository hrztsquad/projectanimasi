"""Check the finished video and prepare it for sending.

    python deliver.py <project> [--max-mb 30]

Checks <project>/final.mp4 (size, fps, length, audio, loudness), writes a contact sheet of the final cut
(build/sheet_final.jpg, one frame every ~2 s) and, when the file is bigger than --max-mb (the limit for
sending to a phone), a smaller copy final_small.mp4 (H.264 CRF 23, then 26 if still too big).
"""
import argparse, json, pathlib, re, subprocess, sys


def ffprobe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout)


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s*(-?[\d.]+) LUFS", tail); p = re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", tail)
    return (float(i.group(1)) if i else None), (p.group(1) if p else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--max-mb", type=float, default=30)
    a = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    proj = pathlib.Path(a.project).resolve(); final = proj / "final.mp4"
    if not final.exists(): sys.exit(f"no {final}: run engine/audio.mjs first")
    info = ffprobe(final); fmt = info["format"]; v = next(s for s in info["streams"] if s["codec_type"] == "video"); au = [s for s in info["streams"] if s["codec_type"] == "audio"]
    num, den = map(int, v["r_frame_rate"].split("/")); fps = num / den; dur = float(fmt["duration"]); mb = int(fmt["size"]) / 1e6
    lufs, peak = loudness(final) if au else (None, None)
    print(f"final.mp4  {v['width']}x{v['height']}  {fps:.2f} fps  {dur:.2f} s  {mb:.1f} MB  video {v['codec_name']}  audio {au[0]['codec_name'] + ' ' + au[0]['sample_rate'] + ' Hz' if au else 'MISSING'}")
    if lufs is not None: print(f"loudness   {lufs:.1f} LUFS integrated, true peak {peak} dBFS  (target about -14 LUFS, peak below -1)")
    problems = []
    if not au: problems.append("no audio track")
    if lufs is not None and abs(lufs + 14) > 1.5: problems.append(f"loudness {lufs:.1f} LUFS is off the -14 target")
    words = proj / "build" / "words.json"
    if words.exists():
        last = json.loads(words.read_text(encoding="utf-8"))["words"][-1]["t1"]
        if dur < last + 0.4: problems.append(f"video ({dur:.1f} s) ends before the voice does ({last + 0.4:.1f} s)")
    every = max(1.5, round(dur / 16, 1))
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("sheet.py")), str(proj), "--video", str(final), "--every", str(every), "--out", str(proj / "build" / "sheet_final.jpg")], check=False)
    if mb > a.max_mb:
        small = proj / "final_small.mp4"
        for crf in (23, 26, 29):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(final), "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(small)], check=True)
            smb = small.stat().st_size / 1e6
            if smb <= a.max_mb: break
        print(f"small copy -> {small}  ({smb:.1f} MB, CRF {crf})")
    else:
        print(f"{mb:.1f} MB is under {a.max_mb:g} MB: send final.mp4 as it is")
    for p in problems: print("PROBLEM: " + p)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
