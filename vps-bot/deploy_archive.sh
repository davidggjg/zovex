#!/usr/bin/env bash
# ZOVEX · ארכיון: העלאת סרטונים נבחרים (תוכן AI) ל-archive.org, ניגון דרך הקישור שלנו.
#   sudo ZOVEX_REF=<SHA> bash deploy_archive.sh [--rollback]
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; HTML=$DIR/admin.html; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/arc_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
for f in fix_archive_store.py fix_archive_store_panel.py fix_nginx_archive.sh; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$LIVE "$PY" "$T/fix_archive_store.py" --revert
  "$PY" "$T/fix_archive_store_panel.py" "$HTML" --revert
  bash "$T/fix_nginx_archive.sh" --remove
  systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
MAIN_PY=$LIVE "$PY" "$T/fix_archive_store.py" --check || die "לא הוחל — שום דבר לא השתנה"
"$PY" "$T/fix_archive_store_panel.py" "$HTML" --check || die "לא הוחל — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" "$T/fix_archive_store.py" || die "השרת לא עודכן"
"$PY" "$T/fix_archive_store_panel.py" "$HTML" || die "הפאנל לא עודכן"
echo
echo "הארכיון יעבוד רק אחרי הפעלה מחדש (הגיבוי ימשיך מאותה נקודה אחרי העלייה)."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    MAIN_PY=$LIVE "$PY" "$T/fix_archive_store.py" --revert
    "$PY" "$T/fix_archive_store_panel.py" "$HTML" --revert
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  bash "$T/fix_nginx_archive.sh"
  echo "✅ פעיל. בפאנל: ייבוא ממאגר ← 📦 ארכיון"
else
  bash "$T/fix_nginx_archive.sh"
  echo "✅ מוחל ומחכה להפעלה הבאה (הבדיקה למעלה תראה 404 עד אז — זה תקין)"
fi
