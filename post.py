#!/usr/bin/env python3
"""Money Math autopost: posts today's Reel or Story to Instagram.

Usage:
  python3 post.py due             # post whatever is due now (used by the schedule)
  python3 post.py reel            # post today's reel right now
  python3 post.py story           # post today's story
  python3 post.py reel --dry-run  # show what would be posted, post nothing
  python3 post.py check           # check token + account
  python3 post.py refresh-token   # refresh the 60-day token, saved encrypted in state/token.enc

Environment:
  IG_TOKEN     long-lived Instagram token (Instagram API with Instagram Login),
               only used until the first refresh
  TOKEN_KEY    optional Fernet key for state/token.enc (default: derived from IG_TOKEN)
  MEDIA_BASE   public base URL of this repo's files, e.g.
               https://<github-user>.github.io/<repo>   (GitHub Pages)

Which day is "today" is computed from config.json -> start_date, in the
timezone given there. Each day has its own posting times in schedule.json
("time" for the reel, "times" for the stories). Every successful post is written to state/posted.json,
so a re-run never posts the same thing twice on one day.
"""
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text())
SCHEDULE = json.loads((ROOT / "schedule.json").read_text())
STATE_FILE = ROOT / "state" / "posted.json"
GRAPH_ROOT_SET = os.environ.get("GRAPH_ROOT") or CONFIG.get("graph_root", "auto")


def graph_root():
    """Instagram-login tokens (IG...) use graph.instagram.com; Facebook/system-user
    tokens (EAA...) use graph.facebook.com."""
    if GRAPH_ROOT_SET != "auto":
        return GRAPH_ROOT_SET
    return "https://graph.facebook.com" if token().startswith("EAA") else "https://graph.instagram.com"


def graph():
    return graph_root() + "/" + CONFIG.get("api_version", "v26.0")


def die(msg):
    print("FEJL:", msg, file=sys.stderr)
    sys.exit(1)


TOKEN_FILE = ROOT / "state" / "token.enc"


def _fernet():
    """Key for state/token.enc: TOKEN_KEY if set, else derived from the
    IG_TOKEN secret (which never changes unless you paste a new one)."""
    import base64
    import hashlib
    from cryptography.fernet import Fernet
    key = os.environ.get("TOKEN_KEY", "").strip()
    if not key:
        seed = os.environ.get("IG_TOKEN", "").strip()
        if not seed:
            return None
        key = base64.urlsafe_b64encode(hashlib.sha256(b"paydaymath:" + seed.encode()).digest()).decode()
    return Fernet(key.encode())


_TOKEN = None


def token():
    """The newest token: state/token.enc (encrypted with secret TOKEN_KEY,
    rewritten by every refresh) or else the IG_TOKEN secret you pasted."""
    global _TOKEN
    if _TOKEN:
        return _TOKEN
    f = _fernet()
    if f and TOKEN_FILE.exists():
        try:
            _TOKEN = f.decrypt(TOKEN_FILE.read_bytes()).decode()
        except Exception:  # a new IG_TOKEN was pasted: start from that one
            print("state/token.enc passer ikke til IG_TOKEN, bruger IG_TOKEN.")
    if not _TOKEN:
        _TOKEN = os.environ.get("IG_TOKEN", "").strip()
    if not _TOKEN:
        die("IG_TOKEN mangler (GitHub secret IG_TOKEN).")
    return _TOKEN


def save_token(new):
    f = _fernet()
    if not f:
        die("IG_TOKEN mangler, så den nye token kan ikke gemmes.")
    TOKEN_FILE.parent.mkdir(exist_ok=True)
    TOKEN_FILE.write_bytes(f.encrypt(new.encode()))


def api(method, path, **params):
    params["access_token"] = token()
    url = path if path.startswith("http") else f"{graph()}/{path}"
    r = requests.request(method, url, params=params if method == "GET" else None,
                         data=params if method != "GET" else None, timeout=60)
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text}
    if r.status_code >= 400 or "error" in body:
        die(f"{method} {path} -> {r.status_code}: {json.dumps(body)[:800]}")
    return body


def now_local():
    fake = os.environ.get("FAKE_NOW")  # only for tests, e.g. 2026-12-28T15:20
    if fake:
        return dt.datetime.fromisoformat(fake)
    return dt.datetime.now(ZoneInfo(CONFIG.get("timezone", "Europe/Copenhagen")))


def today_index():
    today = now_local().date()
    start = dt.date.fromisoformat(CONFIG["start_date"])
    return today, (today - start).days


def pick(kind):
    today, n = today_index()
    key = {"reel": "reels", "story": "stories"}[kind]
    items = SCHEDULE[key]
    if not items:
        return today, None
    if n < 0:
        print(f"Starter først {CONFIG['start_date']}. Intet at poste i dag.")
        return today, None
    loop = CONFIG.get("loop_" + key, kind == "story")
    if n >= len(items):
        if not loop:
            print(f"Alle {len(items)} {key} er postet. Læg nye i schedule.json.")
            return today, None
        n = n % len(items)
    return today, items[n]


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return []


def save_state(entries):
    STATE_FILE.parent.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")


def media_url(rel):
    base = os.environ.get("MEDIA_BASE", "").rstrip("/")
    if not base:
        die("MEDIA_BASE mangler (fx https://brugernavn.github.io/repo).")
    return f"{base}/{rel}"


def wait_ready(container_id, minutes=10):
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        s = api("GET", container_id, fields="status_code,status")
        code = s.get("status_code")
        print("  status:", code)
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            die(f"Instagram kunne ikke behandle filen: {s}")
        time.sleep(15)
    die("Instagram blev ikke færdig med at behandle videoen inden for 10 minutter.")


def publish(kind, item, rel, dry_run=False):
    url = media_url(rel)
    is_video = rel.lower().endswith((".mp4", ".mov"))
    params = {}
    if kind == "reel":
        params = {"media_type": "REELS", "video_url": url,
                  "caption": item["caption"], "share_to_feed": "true"}
        if item.get("ai_label"):
            params["is_ai_generated"] = "true"
        if "thumb_offset" in item:
            params["thumb_offset"] = str(item["thumb_offset"])
    else:
        params = {"media_type": "STORIES"}
        params["video_url" if is_video else "image_url"] = url
        if item.get("ai_label"):
            params["is_ai_generated"] = "true"
    print(f"{kind.upper()} dag {item.get('day')}: {item.get('title', rel)}")
    print("  fil:", url)
    if dry_run:
        print("  (dry-run: intet postet)")
        if "caption" in params:
            print("  caption:\n" + params["caption"])
        return None
    head = requests.head(url, timeout=30, allow_redirects=True)
    if head.status_code != 200:
        die(f"Filen kan ikke hentes offentligt ({head.status_code}): {url}")
    me = CONFIG.get("ig_user_id") or "me"
    c = api("POST", f"{me}/media", **params)
    cid = c["id"]
    print("  container:", cid)
    if is_video:
        wait_ready(cid)
    else:
        time.sleep(5)
    p = api("POST", f"{me}/media_publish", creation_id=cid)
    print("  POSTET, media id:", p["id"])
    return p["id"]


def main():
    args = sys.argv[1:]
    if not args:
        die(__doc__)
    cmd, dry = args[0], "--dry-run" in args
    if cmd == "check":
        uid = CONFIG.get("ig_user_id") or "me"
        me = api("GET", uid, fields="username,name")
        print(json.dumps(me, indent=2))
        lim = api("GET", f"{uid}/content_publishing_limit", fields="quota_usage,config")
        print(json.dumps(lim, indent=2))
        return
    if cmd == "refresh-token":
        r = requests.get(f"{graph_root()}/refresh_access_token",
                         params={"grant_type": "ig_refresh_token",
                                 "access_token": token()}, timeout=60).json()
        if "access_token" not in r:
            # system-user tokens never expire and can't be refreshed: fine if it still works
            me = api("GET", CONFIG.get("ig_user_id") or "me", fields="username")
            print(f"Token kan ikke fornyes ({r.get('error', {}).get('message', r)}), "
                  f"men virker stadig for @{me.get('username')}. Intet at gøre.")
            return
        save_token(r["access_token"])
        print(f"Token fornyet og gemt krypteret. Gælder {r.get('expires_in', 0) // 86400} dage.")
        return
    if cmd == "due":  # run by the schedule every 30 min
        for kind in ("reel", "story"):
            run_kind(kind, dry, only_due=True)
        return
    if cmd not in ("reel", "story"):
        die(f"Ukendt kommando: {cmd}")
    run_kind(cmd, dry, only_due=False)  # manual: post today's now


def run_kind(cmd, dry, only_due):
    today, item = pick(cmd)
    if item is None:
        return
    if cmd == "story" and not CONFIG.get("post_stories", True):
        print("Stories er slået fra i config.json (post_stories).")
        return
    now = now_local().strftime("%H:%M")
    state = load_state()
    files = item["files"] if "files" in item else [item["file"]]
    times = item.get("times") or [item.get("time", "00:00")] * len(files)
    for i, rel in enumerate(files):
        if any(e["date"] == today.isoformat() and e["kind"] == cmd and e["file"] == rel
               for e in state):
            print(f"{rel} er allerede postet i dag.")
            continue
        when = times[i] if i < len(times) else times[-1]
        if only_due and now < when:
            print(f"{cmd} {rel}: planlagt kl. {when}, klokken er {now}. Venter.")
            break  # keep order: story 2 never before story 1
        mid = publish(cmd, item, rel, dry)
        if mid:
            state.append({"date": today.isoformat(), "kind": cmd, "day": item.get("day"),
                          "file": rel, "time": now, "media_id": mid})
            save_state(state)  # save after each, so a crash never double-posts

if __name__ == "__main__":
    main()
