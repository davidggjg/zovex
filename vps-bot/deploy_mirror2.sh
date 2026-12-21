#!/usr/bin/env bash
# ZOVEX · גיבוי וייבוא ערוצים: הרבה מקורות → יעדים, בכל החשבונות, ואז מעקב חי (מחליף את גרסה 1).
#   sudo ZOVEX_REF=<SHA> bash deploy_mirror2.sh [--rollback]
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; HTML=$DIR/admin.html; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/mir2_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
for f in fix_channel_mirror2.py fix_channel_mirror2_panel.py fix_channel_mirror2_panel_v20.py fix_channel_mirror_panel.py; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$LIVE "$PY" "$T/fix_channel_mirror2.py" --revert
  "$PY" "$T/fix_channel_mirror2_panel.py" "$HTML" --revert
  systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi
MAIN_PY=$LIVE "$PY" "$T/fix_channel_mirror2.py" --check || die "לא הוחל — שום דבר לא השתנה"
"$PY" "$T/fix_channel_mirror2_panel.py" "$HTML" --check || die "לא הוחל — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" "$T/fix_channel_mirror2.py" || die "השרת לא עודכן"
"$PY" "$T/fix_channel_mirror2_panel.py" "$HTML" || die "הפאנל לא עודכן"
echo
echo "הגיבוי יופיע בפאנל (טאב 'ייבוא ממאגר') אחרי הפעלה מחדש."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    MAIN_PY=$LIVE "$PY" "$T/fix_channel_mirror2.py" --revert
    "$PY" "$T/fix_channel_mirror2_panel.py" "$HTML" --revert
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  echo "✅ פעיל. פתח בפאנל: ייבוא ממאגר ← 🛟 גיבוי וייבוא ערוצים"
else
  echo "✅ מוחל ומחכה להפעלה הבאה"
fi
