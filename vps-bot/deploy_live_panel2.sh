#!/usr/bin/env bash
# ZOVEX · פאנל שידורים חיים: קטגוריה לכל ערוץ, מחיקה מיידית, שמירה מהירה.
# רק admin.html — בלי restart.  ‎--rollback‎ מחזיר.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
P=/opt/zovex-bot/admin.html
T=$(mktemp /tmp/lp2_XXXX.py); trap 'rm -f "$T"' EXIT
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/fix_live_panel2.py" -o "$T" || { echo "❌ הורדה נכשלה"; exit 1; }
if [ "${1:-}" = "--rollback" ]; then python3 "$T" "$P" --revert; exit 0; fi
python3 "$T" "$P"
