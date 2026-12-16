"""Start a video project from the starter template or one of the finished examples.

    python new_project.py <dest> [--from starter|microwave|wifi] [--title "How X works"] [--vertical]

Creates <dest>/shot.html, <dest>/build/ and, if missing, a script.txt stub. Never overwrites an existing
shot.html (pass --force to replace it). --vertical makes a 1080x1920 project (starter only; the examples
are framed for 16:9).
"""
import argparse, pathlib, re, shutil, sys

SKILL = pathlib.Path(__file__).resolve().parent.parent
SOURCES = {"starter": SKILL / "templates" / "starter.html", "microwave": SKILL / "examples" / "microwave" / "shot.html", "wifi": SKILL / "examples" / "wifi" / "shot.html"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dest")
    ap.add_argument("--from", dest="src", default="starter", choices=SOURCES)
    ap.add_argument("--title")
    ap.add_argument("--vertical", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    dest = pathlib.Path(a.dest).resolve(); dest.mkdir(parents=True, exist_ok=True); (dest / "build").mkdir(exist_ok=True)
    shot = dest / "shot.html"
    if shot.exists() and not a.force: sys.exit(f"{shot} already exists (use --force to replace it)")
    html = SOURCES[a.src].read_text(encoding="utf-8")
    if a.title: html = re.sub(r"<title>.*?</title>", f"<title>{a.title}</title>", html, count=1)
    if a.vertical:
        if a.src != "starter": sys.exit("--vertical only works with --from starter")
        html = html.replace("width: 1920, height: 1080,", "width: 1080, height: 1920,", 1)
    shot.write_text(html, encoding="utf-8")
    script = dest / "script.txt"
    if not script.exists():
        script.write_text("# One caption line per line. Lines starting with # are ignored.\n", encoding="utf-8")
    print(f"project: {dest}\n  shot.html  <- {SOURCES[a.src].relative_to(SKILL)}\n  script.txt {'(kept)' if script.stat().st_size > 80 else '(stub: write the script here)'}\n  build/     voice.mp3 + words.json go here (voice_in.py / free_voice.py)")


if __name__ == "__main__":
    main()
