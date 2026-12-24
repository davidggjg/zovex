#!/usr/bin/env bash
# ZOVEX · פאנל: (1) כתובת URL תפוסה/פנויה  (2) כפילויות — אותו TMDB / שם+שנה / קישור,
# עם קישור לדף הקיים באתר ושאלה "לשמור בכל זאת?". רק הפאנל — בלי הפעלה מחדש.
#   sudo ZOVEX_REF=<SHA> bash deploy_dup_check.sh [--rollback]
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
HTML=/opt/zovex-bot/admin.html
T=$(mktemp -d /tmp/dup_XXXX); trap 'rm -rf "$T"' EXIT
for f in fix_panel_slug_check.py fix_panel_dup_check.py; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || { echo "❌ הורדה נכשלה ($f)"; exit 1; }
done
if [ "${1:-}" = "--rollback" ]; then
  python3 "$T/fix_panel_dup_check.py" "$HTML" --revert
  python3 "$T/fix_panel_slug_check.py" "$HTML" --revert
  exit 0
fi
python3 "$T/fix_panel_slug_check.py" "$HTML" --check && python3 "$T/fix_panel_slug_check.py" "$HTML" || exit 1
python3 "$T/fix_panel_dup_check.py" "$HTML" --check && python3 "$T/fix_panel_dup_check.py" "$HTML" || exit 1
echo "✅ רענן את הפאנל."
