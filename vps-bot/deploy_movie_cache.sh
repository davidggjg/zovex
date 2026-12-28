#!/usr/bin/env bash
# ZOVEX · סרט שצופים בו יורד לשרת ומוגש משם.
#   sudo bash deploy_movie_cache.sh              # מתקין ושואל אם להפעיל מחדש
#   sudo bash deploy_movie_cache.sh --rollback   # מסיר ומוחק את הסרטים השמורים (רק את ההעתקים)
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
MOD=$DIR/zv_movie_cache.py; HERE=$(cd "$(dirname "$0")" && pwd)
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
patch(){ "$PY" -W ignore "$HERE/fix_movie_cache.py" "$LIVE" "$@"; }
undo(){ [ "$HAD" = 1 ] || patch --revert; if [ -f "$MOD.bak" ]; then mv "$MOD.bak" "$MOD"; else rm -f "$MOD"; fi; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$LIVE" ] || die "לא נמצא $LIVE — זה לא שרת ההזרמה"
[ -f "$HERE/fix_movie_cache.py" ] && [ -f "$HERE/zv_movie_cache.py" ] || die "חסרים קבצים ליד הסקריפט"

if [ "${1:-}" = "--rollback" ]; then
  patch --revert || die "לא הוסר"
  systemctl restart $SVC; wait_up || die "/ping לא ענה: journalctl -u $SVC -n 30"
  rm -f "$MOD" "$MOD.bak"
  for d in /var/cache/zovex-movies $DIR/data/movie_cache; do [ -d "$d" ] && find "$d" -maxdepth 1 -type f \( -name '*.bin' -o -name '*.map*' \) -delete; done
  echo "✅ הוסר. ההזרמה כמו קודם"; exit 0
fi

HAD=0; patch --check >/dev/null 2>&1 && HAD=1      # עדכון של גרסה מותקנת: ביטול מחזיר אליה ולא מסיר
rm -f "$MOD.bak"; [ -f "$MOD" ] && cp -p "$MOD" "$MOD.bak"
"$PY" -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$HERE/zv_movie_cache.py" || die "הקובץ פגום"
install -m 644 "$HERE/zv_movie_cache.py" "$MOD"
patch || { undo >/dev/null; die "לא הותקן — שום דבר לא השתנה"; }
echo; df -h / | awk 'NR==2{print "פנוי בדיסק: "$4}'
echo "ההפעלה מחדש עוצרת לרגע את הצפיות, והבוטים חוזרים תוך כמה דקות. ייבוא שרץ עכשיו ייעצר."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " a < /dev/tty
[ "$a" = y ] || [ "$a" = Y ] || { echo "✅ מותקן ומחכה. ייכנס לפעולה בהפעלה הבאה: sudo systemctl restart $SVC"; exit 0; }
systemctl restart $SVC
if ! wait_up || [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' $API/stream/cache)" != 200 ]; then
  echo "⚠️ לא עלה כמו שצריך — מחזיר לקודם"; undo; systemctl restart $SVC; wait_up; die "הוחזר לגרסה הקודמת"
fi
echo "✅ פעיל. ניהול: https://zovex.duckdns.org/stream/cache  (סיסמת הפאנל)"
