#!/usr/bin/env python3
"""ZOVEX · שרת הקבצים של הטורנטים, רץ על השרת *השני* (זה שבו יושבים הקבצים).

מאזין רק על 127.0.0.1. האתר בשרת הראשי מגיע אליו דרך המנהרה המוצפנת:
  GET  /files/...          הורדה (כולל Range) ורשימת תיקייה, רק מתוך complete
  POST /api/maketorrent    יצירת .torrent מקובץ שהסתיים (אותו ממשק כמו ב-main.py)
  GET  /health

הגדרות מהסביבה: QBT_FILES_PORT, QBT_API_PORT, QBT_DL_ROOT, QBT_PASS_FILE
"""
import hmac, html, json, mimetypes, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

PORT = int(os.environ.get("QBT_FILES_PORT", "18081"))
API = f"http://127.0.0.1:{os.environ.get('QBT_API_PORT', '8080')}/api/v2/app/version"
BASE = (Path(os.environ.get("QBT_DL_ROOT", "/home/torrents")) / "complete").resolve()
PASS_FILE = Path(os.environ.get("QBT_PASS_FILE", "/etc/qbt-webui.pass"))


def inside(rel):
    """נתיב בתוך complete, או None אם הוא מנסה לצאת ממנה."""
    if "\0" in rel:
        return None
    p = (BASE / rel.strip("/")).resolve()
    return p if p == BASE or BASE in p.parents else None


def size(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f}{u}" if u in ("B", "KB") else f"{n:.1f}{u}"
        n /= 1024


def parse_range(h, total):
    """(התחלה, סוף) · None = בלי Range · False = טווח לא חוקי."""
    m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", h or "")
    if not m or not (m[1] or m[2]):
        return None
    if m[1]:
        a, b = int(m[1]), min(int(m[2]) if m[2] else total - 1, total - 1)
    else:
        a, b = max(0, total - int(m[2])), total - 1
    return (a, b) if a <= b and a < total else False


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 120

    def log_message(self, *a):          # ה-announce של הטרקר אישי — לא כותבים בקשות ללוג
        pass

    def out(self, code, body=b"", ctype="application/json; charset=utf-8", **hd):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in hd.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def err(self, code, text):
        self.out(code, {"detail": text})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/health":
            return self.out(200, {"ok": True})
        if not path.startswith("/files/"):
            return self.err(404, "לא נמצא")
        p = inside(path[len("/files/"):])
        if p is None or not p.exists():
            return self.err(404, "הקובץ לא נמצא")
        if p.is_dir():
            if not path.endswith("/"):
                return self.out(301, Location=quote(path) + "/")
            return self.listing(p, path)
        return self.file(p)

    def listing(self, d, path):
        rows = [] if d == BASE else ['<li><a href="../">⬆ חזרה</a></li>']
        for x in sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            try:
                st = x.stat()
            except OSError:
                continue
            s = "/" if x.is_dir() else ""
            info = "" if s else f" <small>{size(st.st_size)}</small>"
            rows.append(f'<li><a href="{quote(x.name)}{s}"><bdi>{html.escape(x.name)}{s}</bdi></a>{info}</li>')
        self.out(200, ('<!DOCTYPE html><html lang="he" dir="rtl"><meta charset="utf-8">'
                       '<meta name="viewport" content="width=device-width"><title>קבצים</title>'
                       '<style>body{font:16px system-ui;background:#0b0b0f;color:#f0f0f4;padding:16px}'
                       'a{color:#e91e8c}li{margin:10px 0}small{color:#8b8b96}</style>'
                       f"<h3><bdi>{html.escape(path)}</bdi></h3><ul>{''.join(rows)}</ul></html>").encode(),
                 "text/html; charset=utf-8")

    def file(self, p):
        try:
            f = open(p, "rb")
        except OSError:
            return self.err(403, "אין גישה לקובץ")
        with f:
            st = os.fstat(f.fileno())
            total = st.st_size
            r = parse_range(self.headers.get("Range"), total)
            if r is False:
                return self.out(416, Content_Range=f"bytes */{total}")
            a, b = r or (0, total - 1)
            self.send_response(206 if r else 200)
            self.send_header("Content-Type", mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
            self.send_header("Content-Length", str(b - a + 1))
            if r:
                self.send_header("Content-Range", f"bytes {a}-{b}/{total}")
            self.end_headers()
            if self.command == "HEAD" or total == 0:
                return
            self.wfile.flush()
            try:
                self.connection.sendfile(f, a, b - a + 1)
            except (ConnectionError, TimeoutError):
                self.close_connection = True

    # ── יצירת טורנט ──
    def authed(self, pw):
        """מי שמחובר לדף הטורנטים (העוגייה תקפה מול qBittorrent), או מי ששלח את הסיסמה."""
        ck = self.headers.get("Cookie")
        if ck:
            try:
                with urllib.request.urlopen(urllib.request.Request(API, headers={"Cookie": ck}), timeout=8) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
        try:
            real = PASS_FILE.read_text(encoding="utf-8").strip()
        except OSError:
            return False
        return bool(real) and hmac.compare_digest(str(pw or "").encode("utf-8", "replace"), real.encode())

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if urlsplit(self.path).path != "/api/maketorrent" or n > 65536:
            self.close_connection = True
            return self.err(404, "לא נמצא")
        try:
            q = json.loads(self.rfile.read(n))
            assert isinstance(q, dict)
        except Exception:
            return self.err(400, "בקשה לא תקינה")
        if not self.authed(q.get("password")):
            return self.err(401, "לא מחובר — התחבר בדף הטורנטים.")
        ann, name = str(q.get("announce") or "").strip(), str(q.get("name") or "").strip().strip("/")
        if not re.match(r"^(https?|udp)://", ann):
            return self.err(400, "announce URL לא תקין — צריך להתחיל ב-http:// או https://")
        p = inside(name) if name else None
        if p is None or p == BASE:
            return self.err(400, "נתיב לא חוקי")
        if not p.exists():
            return self.err(404, f"הפריט לא נמצא: {name}")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", p.name) or "download"
        tmp = tempfile.mkdtemp()
        try:
            o = Path(tmp) / (safe + ".torrent")
            cmd = ["mktorrent", "-a", ann, "-o", str(o)] + (["-p"] if q.get("private", True) else []) + [str(p)]
            r = subprocess.run(cmd, capture_output=True, timeout=600)
            if r.returncode or not o.exists():
                return self.err(500, "mktorrent נכשל: " + r.stderr.decode("utf-8", "ignore")[:200].strip())
            self.out(200, o.read_bytes(), "application/x-bittorrent",
                     Content_Disposition=f'attachment; filename="{safe}.torrent"')
        except subprocess.TimeoutExpired:
            self.err(504, "יצירת הטורנט ארכה יותר מדי")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
