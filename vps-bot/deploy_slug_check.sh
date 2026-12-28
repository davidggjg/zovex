#!/usr/bin/env bash
# ZOVEX · פאנל: בדיקה חיה אם "כתובת URL באנגלית" כבר תפוסה. רק הפאנל — בלי הפעלה מחדש.
#   sudo ZOVEX_REF=<SHA> bash deploy_slug_check.sh [--rollback]
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
HTML=/opt/zovex-bot/admin.html
T=$(mktemp -d /tmp/slug_XXXX); trap 'rm -rf "$T"' EXIT
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/fix_panel_slug_check.py" -o "$T/f.py" || { echo "❌ הורדה נכשלה"; exit 1; }
if [ "${1:-}" = "--rollback" ]; then python3 "$T/f.py" "$HTML" --revert; exit 0; fi
python3 "$T/f.py" "$HTML" --check && python3 "$T/f.py" "$HTML" && echo "✅ רענן את הפאנל."
