"""Contact sheets for looking at the work: a grid of labelled frames (ffmpeg only, no Python imaging libs).

    python sheet.py <project> [--tag a_]                        stills: build/still_<tag>*.jpg -> build/sheet_<tag>.jpg
    python sheet.py <project> --video build/video.mp4 --every 1.5   one frame every 1.5 s of a render -> build/sheet_video.jpg
    options: --cols 4  --width 480 (px per tile)  --out <file>
"""
import argparse, os, pathlib, re, subprocess, sys


def font_opt():
    for f in ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f): return "fontfile='" + f.replace(":", "\\:") + "':"
    return ""


def probe_size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    w, h = out.split(",")[:2]; return int(w), int(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--tag", default="")
    ap.add_argument("--video")
    ap.add_argument("--every", type=float, default=1.5)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--width", type=int, default=480)
    ap.add_argument("--out")
    a = ap.parse_args()
    proj = pathlib.Path(a.project).resolve(); build = proj / "build"
    F = font_opt()
    if a.video:
        v = pathlib.Path(a.video); v = v if v.is_absolute() else (proj / v)
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)], capture_output=True, text=True).stdout.strip())
        n = max(1, int(dur / a.every)); rows = -(-n // a.cols)
        out = pathlib.Path(a.out) if a.out else build / "sheet_video.jpg"
        vf = (f"fps=1/{a.every},scale={a.width}:-2,drawtext={F}text='%{{pts\\:hms}}':x=8:y=8:fontsize={max(12, a.width // 22)}:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=4,"
              f"tile={a.cols}x{rows}:padding=4:margin=4:color=black")
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(v), "-vf", vf, "-frames:v", "1", "-q:v", "3", str(out)], capture_output=True, text=True)
        if r.returncode: sys.exit(r.stderr)
        print(f"sheet -> {out}  ({n} frames, every {a.every} s)"); return
    pat = re.compile(r"^still_" + re.escape(a.tag) + r"(\d+(?:\.\d+)?)\.jpg$")
    files = sorted(((float(m.group(1)), f) for f in build.iterdir() if (m := pat.match(f.name))), key=lambda x: x[0])
    if not files: sys.exit(f"no build/still_{a.tag}*.jpg (render some with render.mjs --stills ... --tag {a.tag})")
    w0, h0 = probe_size(files[0][1]); tw = a.width; th = round(h0 * tw / w0 / 2) * 2
    cols = min(a.cols, len(files)); rows = -(-len(files) // cols)
    args = ["ffmpeg", "-y", "-v", "error"]
    fc = []
    for i, (t, f) in enumerate(files):
        args += ["-i", str(f)]
        fc.append(f"[{i}:v]scale={tw}:{th},drawtext={F}text='{t:.2f} s':x=8:y=8:fontsize={max(12, tw // 22)}:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=4,pad={tw + 4}:{th + 4}:2:2:black[v{i}]")
    out = pathlib.Path(a.out) if a.out else build / f"sheet_{a.tag or 'stills'}.jpg".replace("_.", ".")
    if len(files) == 1:
        fc.append("[v0]null[out]")
    else:
        layout = "|".join(f"{(i % cols) * (tw + 4)}_{(i // cols) * (th + 4)}" for i in range(len(files)))
        fc.append("".join(f"[v{i}]" for i in range(len(files))) + f"xstack=inputs={len(files)}:layout={layout}:fill=black[out]")
    r = subprocess.run(args + ["-filter_complex", ";".join(fc), "-map", "[out]", "-frames:v", "1", "-q:v", "3", str(out)], capture_output=True, text=True)
    if r.returncode: sys.exit(r.stderr)
    print(f"sheet -> {out}  ({len(files)} stills, {cols}x{rows})")


if __name__ == "__main__":
    main()
