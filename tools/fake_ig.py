# Minimal fake of graph.instagram.com content publishing, strict about inputs.
import json, sys, urllib.request, urllib.parse, itertools, subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
TOKEN = "TESTTOKEN"; ids = itertools.count(1000); containers = {}; log = []
def probe(url):
    with urllib.request.urlopen(url) as r:
        ctype = r.headers.get("Content-Type"); data = r.read()
    return ctype, data
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
    def params(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        n = int(self.headers.get("Content-Length") or 0)
        if n: q.update(urllib.parse.parse_qsl(self.rfile.read(n).decode()))
        return u.path, q
    def err(self, msg): log.append(("ERROR", msg)); self.send(400, {"error": {"message": msg}})
    def do_GET(self):
        path, q = self.params()
        if path == "/refresh_access_token":
            if q.get("grant_type") != "ig_refresh_token" or q.get("access_token") != TOKEN: return self.err("bad refresh")
            return self.send(200, {"access_token": "NEWTOKEN", "token_type": "bearer", "expires_in": 5184000})
        if q.get("access_token") != TOKEN: return self.err("bad token")
        if path == "/v26.0/me": return self.send(200, {"user_id": "1784", "username": "moneymath.test", "account_type": "MEDIA_CREATOR"})
        if path.endswith("/content_publishing_limit"): return self.send(200, {"data": [{"quota_usage": len([l for l in log if l[0]=="PUBLISHED"]), "config": {"quota_total": 100}}]})
        cid = path.split("/")[-1]
        if cid in containers:
            c = containers[cid]; c["polls"] += 1
            return self.send(200, {"status_code": "FINISHED" if c["polls"] >= 2 else "IN_PROGRESS", "id": cid})
        self.err("unknown " + path)
    def do_POST(self):
        path, q = self.params()
        if q.get("access_token") != TOKEN: return self.err("bad token")
        if path == "/v26.0/me/media":
            mt = q.get("media_type")
            if mt not in ("REELS", "STORIES"): return self.err("media_type")
            url = q.get("video_url") or q.get("image_url")
            if not url: return self.err("no url")
            ctype, data = probe(url)
            info = {"type": mt, "url": url, "ctype": ctype, "bytes": len(data), "ai": q.get("is_ai_generated"),
                    "caption_len": len(q.get("caption", "")), "share_to_feed": q.get("share_to_feed"), "thumb": q.get("thumb_offset")}
            if mt == "REELS" and not q.get("video_url"): return self.err("reel needs video_url")
            if q.get("image_url") and not ctype.startswith("image/jpeg"): return self.err("image must be jpeg, got " + ctype)
            if q.get("video_url") and ctype != "video/mp4": return self.err("video ctype " + ctype)
            if len(q.get("caption", "")) > 2200: return self.err("caption too long")
            cid = str(next(ids)); containers[cid] = {"polls": 0, **info}; log.append(("CONTAINER", cid, info))
            return self.send(200, {"id": cid})
        if path == "/v26.0/me/media_publish":
            cid = q.get("creation_id")
            if cid not in containers: return self.err("no container")
            if containers[cid]["type"] == "REELS" and containers[cid]["polls"] < 2: return self.err("not ready")
            mid = "M" + cid; log.append(("PUBLISHED", mid, containers[cid]["type"], containers[cid]["url"]))
            return self.send(200, {"id": mid})
        self.err("unknown POST " + path)
    def do_DELETE(self): self.err("no")
class S(ThreadingHTTPServer):
    pass
if __name__ == "__main__":
    import atexit
    srv = S(("127.0.0.1", 8901), H)
    import signal
    def bye(*a):
        json.dump(log, open("/tmp/igtest/log.json", "w"), indent=1); sys.exit(0)
    signal.signal(signal.SIGTERM, bye)
    srv.serve_forever()
