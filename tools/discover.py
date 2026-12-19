#!/usr/bin/env python3
"""Read new posts from big finance accounts (read only) via the official
Instagram Graph API "business_discovery" field, and save them to
state/discovery.json. Nothing is posted, liked, followed or commented.

The daily comment-suggestion list is built from that file, so it works
without anyone's computer being on.

Usage:  python3 tools/discover.py
Accounts: config.json -> watch_accounts
"""
import datetime as dt
import json
import sys
from pathlib import Path

import os

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import post  # noqa: E402  (token + Graph host + config)

OUT = post.ROOT / "state" / "discovery.json"
MAX_AGE_H = 72
PER_ACCOUNT = 6
FIELDS = ("caption,permalink,timestamp,media_type,like_count,comments_count")
# business_discovery only exists on graph.facebook.com and needs a Facebook-login
# token with instagram_basic + instagram_manage_insights + pages_read_engagement.
# Put such a token (e.g. a never-expiring Page token) in secret IG_DISCOVERY_TOKEN;
# without it the posting token is tried.
DISC_TOKEN = os.environ.get("IG_DISCOVERY_TOKEN", "").strip()


def tok():
    return DISC_TOKEN or post.token()


def host():
    return f"https://graph.facebook.com/{post.CONFIG.get('api_version', 'v26.0')}" if DISC_TOKEN else post.graph()


def fetch(username):
    q = (f"business_discovery.username({username})"
         f"{{username,name,followers_count,media.limit({PER_ACCOUNT}){{{FIELDS}}}}}")
    r = requests.get(f"{host()}/{post.CONFIG['ig_user_id']}",
                     params={"fields": q, "access_token": tok()}, timeout=60)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text[:300]}
    if r.status_code >= 400 or "error" in body:
        err = body.get("error", body)
        return {"ok": False, "error": (err.get("message") if isinstance(err, dict) else str(err))[:300]}
    bd = body["business_discovery"]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=MAX_AGE_H)
    posts = []
    for m in bd.get("media", {}).get("data", []):
        ts = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if ts < cutoff:
            continue
        posts.append({k: m.get(k) for k in ("permalink", "timestamp", "media_type",
                                             "like_count", "comments_count", "caption")})
    return {"ok": True, "name": bd.get("name"), "followers": bd.get("followers_count"), "posts": posts}


def main():
    accounts = post.CONFIG.get("watch_accounts", [])
    print("Graph host:", host(), "| egen discovery-token:", bool(DISC_TOKEN))
    out = {"fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "max_age_hours": MAX_AGE_H, "accounts": {}}
    for u in accounts:
        res = fetch(u)
        out["accounts"][u] = res
        print(f"@{u}: " + (f"{len(res['posts'])} nye opslag" if res["ok"] else f"FEJL {res['error']}"))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    if accounts and not any(a["ok"] for a in out["accounts"].values()):
        post.die("Ingen konti kunne læses (se fejl ovenfor).")


if __name__ == "__main__":
    main()
