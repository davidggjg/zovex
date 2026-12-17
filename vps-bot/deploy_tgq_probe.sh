#!/bin/bash
# ZOVEX · בדיקת איכויות טלגרם (alt_documents / HLS / CDN) — קריאה בלבד.
# לא משנה קבצים של הבוט, לא מפעיל מחדש שום דבר.
#   curl -fsSL ".../vps-bot/deploy_tgq_probe.sh" -o /tmp/p.sh && sudo ZOVEX_REF=<SHA> bash /tmp/p.sh [מספר_סרטים]
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/tg_quality_probe.py" -o "$TMP/probe.py" \
  || { echo "❌ הורדת הסקריפט נכשלה"; exit 1; }

# פייתון עם kurigram (צריך layer חדש כדי לראות alt_documents)
PY=""
for p in "$DIR/venv_k/bin/python" "$DIR/venv/bin/python"; do
  [ -x "$p" ] && "$p" -c "import pyrogram.raw.types as t,sys; sys.exit(0 if 'alt_documents' in t.MessageMediaDocument.__slots__ else 1)" 2>/dev/null && { PY="$p"; break; }
done
if [ -z "$PY" ]; then
  echo "… מתקין kurigram בסביבה זמנית נפרדת (/opt/zovex-tgq)"
  python3 -m venv /opt/zovex-tgq >/dev/null && /opt/zovex-tgq/bin/pip -q install "kurigram==2.2.28" tgcrypto >/dev/null 2>&1 \
    || /opt/zovex-tgq/bin/pip -q install "kurigram==2.2.28" >/dev/null || { echo "❌ התקנת kurigram נכשלה"; exit 1; }
  PY=/opt/zovex-tgq/bin/python
fi
echo "פייתון: $PY"

# API_ID/API_HASH/DATA_DIR מהשירות הרץ (בלי להדפיס אותם)
PID=$(systemctl show zovex-bot -p MainPID --value)
[ -n "$PID" ] && [ "$PID" != "0" ] || { echo "❌ zovex-bot לא רץ"; exit 1; }
set -a
eval "$(tr '\0' '\n' < /proc/$PID/environ | grep -E '^(API_ID|API_HASH|DATA_DIR|BOT_TOKEN)=' | sed -E "s/'/'\\\\''/g; s/^([A-Z_]+)=(.*)$/\1='\2'/")"
set +a
cd "$TMP" && "$PY" -I "$TMP/probe.py" "$@"
