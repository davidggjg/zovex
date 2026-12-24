#!/usr/bin/env python3
"""בדיקה בלבד, לא משנה כלום: האם קישור /stream שלנו נמשך מ-archive.org.

מוריד 24MB מהקישור שלנו, ובזמן הזה מסתכל לאן השרת מחובר.
אחר כך משווה 1MB מהקישור שלנו ל-1MB ישירות מהקובץ ב-archive.org.
הרצה:  sudo python3 archive_check.py "<קישור /stream מלא>"
"""
import hashlib, json, os, re, socket, sys, threading, time, urllib.request
from urllib.parse import urlsplit

STORE = os.environ.get("ARCHIVE_STORE", "/opt/zovex-bot/data/archive_store.json")
MB = 1 << 20


def get(url, start, end):
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}",
                                               "User-Agent": "zovex-check/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(end - start + 1)


def ips(host):
    try:
        return {a[4][0] for a in socket.getaddrinfo(host, None)}
    except OSError:
        return set()


def peers():
    """כתובות ה-IP שהשרת מחובר אליהן עכשיו (ESTABLISHED), מתוך /proc."""
    out = set()
    for path in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            rows = open(path).read().splitlines()[1:]
        except OSError:
            continue
        for ln in rows:
            f = ln.split()
            if f[3] != "01":
                continue
            raw = bytes.fromhex(f[2].split(":")[0])
            raw = b"".join(raw[i:i + 4][::-1] for i in range(0, len(raw), 4))
            if len(raw) == 16 and raw[:12] == b"\0" * 10 + b"\xff\xff":
                raw = raw[12:]
            out.add(socket.inet_ntop(socket.AF_INET if len(raw) == 4 else socket.AF_INET6, raw))
    return out


def main():
    link = sys.argv[1] if len(sys.argv) > 1 else ""
    m = re.search(r"/stream/(-?\d+)/(\d+)", link)
    if not m:
        sys.exit("❌ צריך קישור /stream מלא, בתוך מרכאות")
    key = f"{m.group(1)}:{m.group(2)}"
    it = json.load(open(STORE, encoding="utf-8"))["items"].get(key)
    if not it or it.get("status") != "פעיל":
        sys.exit(f"❌ {key} לא פעיל בארכיון ({(it or {}).get('status', 'לא קיים')}), הצפייה מטלגרם")
    routes = it.get("routes") or [it["url"]]
    print("הכתובות ששמורות בשרת:")
    for r in routes:
        print("  ", r)
    addr = {ip: h for h in {urlsplit(r).hostname for r in routes} for ip in ips(h)}

    res = {}
    def play():
        try:
            res["n"] = len(get(link, 0, 24 * MB - 1))
        except Exception as e:
            res["err"] = e
    t = threading.Thread(target=play, daemon=True)
    seen, t0 = set(), time.time()
    t.start()
    while t.is_alive() and time.time() - t0 < 90:
        seen |= {addr[p] for p in peers() if p in addr}
        time.sleep(0.1)
    if "err" in res or not res.get("n"):
        sys.exit(f"❌ הקישור שלנו לא נפתח: {res.get('err', 'לא הסתיים בזמן')}")
    print(f"\nהורדו {res['n'] / MB:.0f}MB מהקישור שלנו ב-{time.time() - t0:.0f} שניות")
    print("השרת התחבר בזמן הזה אל:", ", ".join(sorted(seen)) or "אף שרת של archive.org")

    same = None
    for r in routes:
        try:
            same = hashlib.md5(get(r, 0, MB - 1)).digest() == hashlib.md5(get(link, 0, MB - 1)).digest()
            break
        except Exception:
            continue
    print("אותו קובץ בדיוק:", {True: "כן", False: "לא", None: "לא הצלחתי להשוות"}[same])
    print("\n" + ("✅ הצפייה מגיעה מ-archive.org" if seen and same is not False
                  else "❌ הצפייה לא הגיעה מ-archive.org (כנראה מטלגרם)"))


if __name__ == "__main__":
    main()
