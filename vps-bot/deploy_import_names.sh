#!/usr/bin/env bash
# ZOVEX · זיהוי שמות כמו METFLIX (ייבוא + בוט העלאה) + ייבוא מהיר.
#   sudo bash deploy_import_names.sh              # מחיל ושואל אם להפעיל מחדש
#   sudo bash deploy_import_names.sh --rollback
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp /tmp/mf_XXXX.py); trap 'rm -f "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/fix_import_names.py" -o "$T" || die "הורדה נכשלה"
if [ "${1:-}" = "--rollback" ]; then
  "$PY" "$T" "$LIVE" --revert; systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
"$PY" "$T" "$LIVE" || die "לא הוחל — שום דבר לא השתנה"
echo
echo "השינוי ייכנס לפעולה רק אחרי הפעלה מחדש (הבוטים עולים מחדש תוך כמה דקות). ייבוא שרץ עכשיו ייעצר."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"; "$PY" "$T" "$LIVE" --revert; systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  echo "✅ פעיל. שלח קובץ לבוט ההעלאה או התחל ייבוא בפאנל (קבצים לדקה: 60)"
else
  echo "✅ מוחל ומחכה. ייכנס לפעולה בהפעלה הבאה (למשל עם התקנה אחרת, או: systemctl restart $SVC)"
fi
