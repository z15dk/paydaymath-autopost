#!/usr/bin/env python3
"""Builds schedule.json + copies media from the project's reel folders.

  python3 tools/build_schedule.py <reels_dir> [<stories_dir>]
<reels_dir> = money-math-street/reels (the folder holding v3-news/).
<stories_dir> = money-math-street/stories (dayNN-1.png, dayNN-2.png ...).
Stories are posted in order dayNN-1, dayNN-2 on day NN. PNG -> JPEG
(the Instagram API only accepts JPEG images).
"""
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
END = "Math, not advice."


def parse_captions(reels):
    caps = {}
    # dag 1-8: "## Dag N: Title (file.mp4)" + lines until next heading
    t = (reels / "v3-news/captions-og-kilder.md").read_text()
    for m in re.finditer(r"^## Dag (\d+): (.+?) \(([^)]+)\)\n(.*?)(?=^## |\Z)", t, re.S | re.M):
        caps[int(m[1])] = (m[2].strip(), m[4].strip())
    # dag 9-30: "**Dag N: Title**" + paragraph
    t = (reels / "v3-news/captions-dag9-30.md").read_text()
    for m in re.finditer(r"^\*\*Dag (\d+): (.+?)\*\*\n(.*?)(?=^\*\*Dag |^## |\Z)", t, re.S | re.M):
        caps[int(m[1])] = (m[2].strip(), m[3].strip())
    return caps


def with_end(caption):
    if END in caption:
        return caption
    # put the fixed line before the hashtags
    m = re.search(r"\s(#\w.*)$", caption, re.S)
    if m:
        return caption[: m.start()].rstrip() + f"\n\n{END} " + m[1]
    return caption + f"\n\n{END}"


def hm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def make_times(n, seed=2026):
    """A different posting time every day (Danish time), fixed by seed so the
    plan is the same every time it's built. Reels 14:00-23:30 (= 8:00-17:30 New
    York), never within 1 hour of the day before. Story 1 10:00-15:00, story 2
    (the answer) 2-4 hours later."""
    rnd = random.Random(seed)
    out, prev = [], None
    for _ in range(n):
        while True:
            reel = rnd.randrange(14 * 60, 23 * 60 + 31, 5)
            if prev is None or abs(reel - prev) >= 60:
                break
        prev = reel
        s1 = rnd.randrange(10 * 60, 15 * 60 + 1, 5)
        s2 = min(s1 + rnd.randrange(120, 241, 5), 23 * 60)
        if abs(s2 - reel) < 30:  # keep story 2 and the reel apart
            s2 = max(s1 + 60, reel - 45)
        out.append({"reel": hm(reel), "stories": [hm(s1), hm(s2)]})
    return out


def main():
    reels = Path(sys.argv[1])
    caps = parse_captions(reels)
    caps[6] = ("Me opening my banking app after the weekend",
               "Just one drink they said 🫠 Tag the friend who was there. "
               "#moneymemes #relatable #weekendvibes #brokelife")
    seo_file = ROOT / "captions-seo.json"
    seo = json.loads(seo_file.read_text()) if seo_file.exists() else {}
    times = make_times(30)
    out_reels = []
    (ROOT / "media/reels").mkdir(parents=True, exist_ok=True)
    for d in range(1, 31):
        src = reels / f"v3-news/day{d:02d}-news.mp4"
        if d == 6:
            src = reels / "day06-banking-app-weekend.mp4"
        dst = ROOT / f"media/reels/day{d:02d}.mp4"
        if not dst.exists():
            shutil.copy2(src, dst)
        title, cap = caps[d]
        if str(d) in seo:  # SEO + follow captions win over the original ones
            cap = seo[str(d)]
        elif d != 6:
            cap = with_end(cap)
        out_reels.append({"day": d, "title": title, "file": f"media/reels/day{d:02d}.mp4",
                          "caption": cap, "thumb_offset": 2500,
                          # AI voice (Kokoro) -> Instagram AI label; day 6 has no voice
                          "ai_label": d != 6, "time": times[d - 1]["reel"]})
    # stories: media/stories/dayNN-K.(png|jpg|mp4) -> one entry per day, K in order
    stories = {}
    sdir = ROOT / "media/stories"
    sdir.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 2:  # copy from the stories folder
        for f in Path(sys.argv[2]).glob("day*-*.*"):
            if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".mp4"):
                shutil.copy2(f, sdir / f.name)
    for f in sorted(sdir.iterdir()):
        if f.suffix.lower() == ".png":
            jpg = f.with_suffix(".jpg")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(f),
                            "-q:v", "2", str(jpg)], check=True)
            f.unlink()
    for f in sorted(sdir.iterdir()):
        m = re.match(r"day(\d+)-(\d+)\.(jpg|jpeg|mp4)$", f.name, re.I)
        if m:
            stories.setdefault(int(m[1]), []).append((int(m[2]), f"media/stories/{f.name}"))
    stories = [{"day": d, "files": [p for _, p in sorted(v)],
                "times": times[(d - 1) % 30]["stories"][:len(v)]} for d, v in sorted(stories.items())]
    (ROOT / "schedule.json").write_text(
        json.dumps({"reels": out_reels, "stories": stories}, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(out_reels)} reels, {len(stories)} story-dage -> schedule.json")


if __name__ == "__main__":
    main()
