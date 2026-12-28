#!/usr/bin/env bash
# ZOVEX · טורנט שעוד יורד לא מעלה לאחרים. כשהוא מסתיים, הוא זורע כרגיל.
#
# שירות קטן (qbt-noseed) בודק כל 15 שניות:
#   • טורנט שעוד יורד (נשאר מה להוריד)  → תקרת העלאה פרטית 1KB/s
#   • טורנט שהסתיים ועדיין עם התקרה הזו → התקרה מוסרת, זורע כרגיל
# טורנטים שכבר הושלמו לא נוגעים בהם. בלי restart ל-qBittorrent — הורדות
# ממשיכות, קבצים וקישורים לא משתנים. אם הורץ קודם qbt_stop_seeding.sh —
# ההגדרות שלו מבוטלות כאן והזריעה של הטורנטים שהושלמו חוזרת.
#
#   sudo bash qbt_dl_noseed.sh            # התקנה
#   sudo bash qbt_dl_noseed.sh --remove   # הסרה + ביטול כל התקרות שהשירות שם
set -u
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך root"
[ -f /etc/qbt-webui.pass ] || die "לא נמצא /etc/qbt-webui.pass"

cat > /usr/local/bin/qbt-noseed <<'PY'
#!/usr/bin/env python3
import http.cookiejar, json, re, sys, time, urllib.parse, urllib.request
CAP = 1024                      # 1KB/s — 0 ב-qBittorrent פירושו "בלי תקרה"
try:
    PORT = re.search(r"^WebUI\\Port=(\d+)", open("/home/qbt/.config/qBittorrent/qBittorrent.conf").read(), re.M).group(1)
except Exception:
    PORT = "8080"
B = f"http://127.0.0.1:{PORT}/api/v2"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    with op.open(B + path, body, timeout=15) as r:
        return r.read().decode()
def login():
    pw = open("/etc/qbt-webui.pass").read().strip()
    return call("/auth/login", {"username": "admin", "password": pw}) == "Ok."
def tick(remove=False):
    ts = json.loads(call("/torrents/info"))
    cap = [t["hash"] for t in ts if not remove and t.get("amount_left", 0) > 0 and t.get("up_limit", 0) != CAP]
    free = [t["hash"] for t in ts if t.get("up_limit", 0) == CAP and (remove or t.get("amount_left", 0) == 0)]
    if cap:  call("/torrents/setUploadLimit", {"hashes": "|".join(cap), "limit": CAP})
    if free: call("/torrents/setUploadLimit", {"hashes": "|".join(free), "limit": 0})
    return len(cap), len(free)
if "--remove" in sys.argv:
    login(); print("הוסרו תקרות מ-%d טורנטים" % tick(remove=True)[1]); sys.exit()
if "--once" in sys.argv:
    login(); c, f = tick(); print("הוגבלו %d שיורדים · שוחררו %d שהסתיימו" % (c, f)); sys.exit()
ok = False
while True:
    try:
        if not ok: ok = login()
        if ok: tick()
    except Exception:
        ok = False
    time.sleep(15)
PY
chmod 700 /usr/local/bin/qbt-noseed

if [ "${1:-}" = "--remove" ]; then
  systemctl disable --now qbt-noseed 2>/dev/null
  /usr/local/bin/qbt-noseed --remove
  rm -f /etc/systemd/system/qbt-noseed.service /usr/local/bin/qbt-noseed
  systemctl daemon-reload; echo "✅ הוסר"; exit 0
fi

# ביטול מה ש-qbt_stop_seeding.sh עשה, אם הורץ (זריעה של מה שהושלם חוזרת)
if [ -f /etc/qbt-prefs-before-stopseed.json ]; then
  python3 - <<'UNDO'
import http.cookiejar, json, re, urllib.parse, urllib.request
try: port = re.search(r"^WebUI\\Port=(\d+)", open("/home/qbt/.config/qBittorrent/qBittorrent.conf").read(), re.M).group(1)
except Exception: port = "8080"
B = f"http://127.0.0.1:{port}/api/v2"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
c = lambda p, d=None: op.open(B + p, urllib.parse.urlencode(d).encode() if d is not None else None, timeout=15).read().decode()
c("/auth/login", {"username": "admin", "password": open("/etc/qbt-webui.pass").read().strip()})
c("/app/setPreferences", {"json": open("/etc/qbt-prefs-before-stopseed.json").read()})
h = [t["hash"] for t in json.loads(c("/torrents/info")) if t.get("amount_left", 1) == 0 and t["state"] in ("pausedUP", "stoppedUP")]
for ep in ("resume", "start"):
    try: c("/torrents/" + ep, {"hashes": "|".join(h) or "none"})
    except Exception: pass
print("↩️  בוטלה עצירת הזריעה הקודמת · %d טורנטים שהושלמו חזרו לזרוע" % len(h))
UNDO
  mv /etc/qbt-prefs-before-stopseed.json /etc/qbt-prefs-before-stopseed.json.used
fi

cat > /etc/systemd/system/qbt-noseed.service <<'U'
[Unit]
Description=ZOVEX: torrents that are still downloading do not upload
After=qbittorrent-nox.service
[Service]
ExecStart=/usr/local/bin/qbt-noseed
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload
/usr/local/bin/qbt-noseed --once || die "החיבור ל-qBittorrent נכשל"
systemctl enable --now qbt-noseed >/dev/null 2>&1 && echo "✅ פעיל — נבדק כל 15 שניות, וממשיך גם אחרי הפעלה מחדש של השרת"
