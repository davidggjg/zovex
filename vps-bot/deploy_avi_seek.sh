#!/usr/bin/env bash
# ZOVEX · AVI בצפייה: המרה בזמן צפייה עם קפיצה לכל מקום (בלי העלאה לטלגרם).
#   sudo ZOVEX_REF=<SHA> bash deploy_avi_seek.sh [--rollback]
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/va_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
for f in fix_avi_seek.py fix_nginx_va.sh; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$LIVE "$PY" "$T/fix_avi_seek.py" --revert
  systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
command -v ffmpeg >/dev/null || die "ffmpeg לא מותקן"
MAIN_PY=$LIVE "$PY" "$T/fix_avi_seek.py" --check || die "לא הוחל — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" "$T/fix_avi_seek.py" || die "השרת לא עודכן"
bash "$T/fix_nginx_va.sh" || echo "⚠️ nginx לא עודכן — שלח לי את הפלט"
echo
echo "עובד רק אחרי הפעלה מחדש (גיבוי הערוצים ימשיך מאותה נקודה)."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    MAIN_PY=$LIVE "$PY" "$T/fix_avi_seek.py" --revert
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  echo "✅ פעיל. AVI באתר ובאפליקציה: קפיצה קדימה/אחורה והמשך צפייה עובדים."
else
  echo "✅ מוחל ומחכה להפעלה הבאה"
fi
