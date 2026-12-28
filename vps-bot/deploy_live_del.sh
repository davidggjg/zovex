#!/usr/bin/env bash
# ZOVEX · פאנל שידורים חיים: כפתור 🗑 מחיקה לצמיתות + תגית קטגוריה ברשימה.
# רק admin.html — בלי restart.  ‎--rollback‎ מחזיר.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
P=/opt/zovex-bot/admin.html
if [ "${1:-}" = "--rollback" ]; then
  [ -f "$P.bak_live" ] && cp "$P.bak_live" "$P" && echo "↩️ שוחזר" || echo "⚠️ אין גיבוי"; exit 0
fi
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
B="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
curl -fsSL "$B/patch_panel_live.py" -o "$T/p.py" && curl -fsSL "$B/panel_live.js" -o "$T/l.js" || { echo "❌ הורדה נכשלה"; exit 1; }
PANEL="$P" JS="$T/l.js" python3 "$T/p.py" && echo "✅ רענן את /admin"
