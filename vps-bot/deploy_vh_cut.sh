#!/usr/bin/env bash
# ZOVEX · תיקון קול בסרטי MKV (ההמרה דילגה על תחילת כל מקטע).
#   sudo bash deploy_vh_cut.sh              # מתקין ושואל אם להפעיל מחדש
#   sudo bash deploy_vh_cut.sh --rollback   # מחזיר לקודם
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
HERE=$(cd "$(dirname "$0")" && pwd); FIX=$HERE/fix_vh_mkv_cut.py
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$LIVE" ] || die "לא נמצא $LIVE — זה לא שרת ההזרמה"
[ -f "$FIX" ] || die "חסר fix_vh_mkv_cut.py ליד הסקריפט"
if [ "${1:-}" = "--rollback" ]; then
  "$PY" "$FIX" "$LIVE" --revert || die "לא הוסר"
  systemctl restart $SVC; wait_up || die "/ping לא ענה: journalctl -u $SVC -n 30"
  echo "✅ הוחזר לקודם"; exit 0
fi
"$PY" "$FIX" "$LIVE" || die "לא הותקן — שום דבר לא השתנה"
echo; echo "ההפעלה מחדש עוצרת לרגע את הצפיות, והבוטים חוזרים תוך כמה דקות. ייבוא שרץ עכשיו ייעצר."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " a < /dev/tty
[ "$a" = y ] || [ "$a" = Y ] || { echo "✅ מותקן ומחכה. ייכנס לפעולה בהפעלה הבאה: sudo systemctl restart $SVC"; exit 0; }
systemctl restart $SVC
wait_up || { echo "⚠️ לא עלה — מחזיר לקודם"; "$PY" "$FIX" "$LIVE" --revert; systemctl restart $SVC; wait_up; die "הוחזר לגרסה הקודמת"; }
echo "✅ פעיל"
