#!/usr/bin/env bash
# עולם הדרמות · עיצוב חדש בכתובת פנימית /new/. האתר הרגיל, הבוט והסטטיסטיקה לא משתנים ואין הפעלה מחדש.
#   sudo ZOVEX_REF=<SHA> bash deploy_drama_new.sh            # התקנה, או רענון אחרי שנוספו סדרות
#   sudo bash deploy_drama_new.sh --remove                   # מוחק רק את /new/
set -u
RAW="https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}/vps-bot"
BASE=${DRAMA_DIR:-/var/www/drama}; NEW=$BASE/site/new; LIB=$BASE/new_design
die(){ echo "❌ $*" >&2; exit 1; }
[ -f "$BASE/site/index.html" ] || die "לא נמצא $BASE/site/index.html — זה לא השרת של אתר הדרמות"
if [ "${1:-}" = "--remove" ]; then rm -rf "$NEW" "$LIB"; echo "✅ /new/ הוסר. האתר הרגיל לא השתנה"; exit 0; fi
if [ -e "$NEW" ] && [ ! -f "$NEW/img/colors.json" ]; then die "כבר קיימת תיקייה $NEW שלא אני יצרתי — לא נגעתי בכלום"; fi
SUM=$(sha256sum < "$BASE/site/index.html")
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
for f in build_drama_new.py drama_art.py drama_new.html; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "ההורדה של $f נכשלה — לא נגעתי בכלום"; done
PY=""
for p in python3 /opt/zovex-bot/venv_k/bin/python /opt/zovex-bot/venv/bin/python; do "$p" -c 'from PIL import Image, features; assert features.check("webp")' 2>/dev/null && { PY=$p; break; }; done
if [ -z "$PY" ]; then echo "מתקין ספריית תמונות…"; apt-get install -y -qq python3-pil >/dev/null 2>&1; python3 -c 'import PIL' 2>/dev/null && PY=python3 || die "חסרה ספריית תמונות: apt-get install python3-pil"; fi
mkdir -p "$LIB" && cp "$T"/* "$LIB/" && "$PY" "$LIB/build_drama_new.py" "$BASE" || die "הבנייה נכשלה. האתר הרגיל לא השתנה"
rm -rf "$LIB/__pycache__"; chmod -R a+rX "$NEW"
[ "$SUM" = "$(sha256sum < "$BASE/site/index.html")" ] && echo "✅ האתר הרגיל לא השתנה"
# הכתובת: לפי nginx ולפי המנהרה
python3 - "$BASE" <<'P'
import re, subprocess, sys, urllib.request
def sh(*c):
    try: return subprocess.run(c, capture_output=True, text=True, timeout=30).stdout
    except Exception: return ""
urls, hosts = [], []
for b in re.split(r"\n\s*server\s*\{", sh("nginx", "-T")):
    if sys.argv[1] + "/site" in b:
        for m in re.findall(r"server_name\s+([^;]+);", b): hosts += [h for h in m.split() if "." in h and h not in hosts]
        for loc in re.findall(r"location\s+(?:\^~\s+)?(/[\w/-]+/)\s*\{[^}]*" + re.escape(sys.argv[1]) + "/site", b): urls += [f"https://{h}{loc}new/" for h in hosts]
urls = urls or [f"https://{h}/new/" for h in hosts]
t = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", sh("journalctl", "-u", "drama-tunnel", "--no-pager", "-n", "4000"))
if t: urls.append(t[-1] + "/new/")
ok = False
for u in urls:
    try: good = "id=\"flag\"" in urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read().decode()
    except Exception: good = False
    ok |= good; print(("✅ " if good else "… לא נענה מכאן: ") + u)
if not ok: print("לפתוח את הכתובת הרגילה של האתר ולהוסיף בסוף: /new/")
P
