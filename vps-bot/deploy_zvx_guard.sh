#!/bin/bash
# התקנת zv_guard (הגנה על המדיה) עם בדיקה ושחזור אוטומטי. --rollback להסרה.
#
#   curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/<SHA>/vps-bot/deploy_zvx_guard.sh" -o /tmp/g.sh
#   sudo ZOVEX_REF=<SHA> bash /tmp/g.sh
#
# מתקין במצב monitor לאתר ו-off לאפליקציה: רק מודד, לא חוסם. המעבר ל-enforce
# נעשה אחר כך בקריאה ל-/admin/guard (ראו ZVX-GUARD.md).
set -e
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT

curl -fsSL "$RAW/fix_zvx_guard.py" -o "$T/fix.py"
curl -fsSL "$RAW/zv_guard.py"      -o "$T/zv_guard.py"

if [ "$1" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 "$T/fix.py" --revert
  rm -f "$DIR/zv_guard.py"
  systemctl restart zovex-bot
  echo "✓ ההגנה הוסרה"
  exit 0
fi

# הצפנה נשענת על cryptography — כבר דרישה של zv_tokens, אבל בודקים כדי
# לא לגלות את זה רק אחרי restart.
"$DIR/venv_k/bin/python" -c "import cryptography, httpx" 2>/dev/null \
  || { echo "✗ חסרות ספריות (cryptography/httpx) ב-venv_k"; exit 1; }

cp "$DIR/main.py" "$T/main.py.before"
install -m 644 "$T/zv_guard.py" "$DIR/zv_guard.py"
MAIN_PY=$DIR/main.py python3 "$T/fix.py"
python3 -m py_compile "$DIR/main.py" || {
  cp "$T/main.py.before" "$DIR/main.py"; echo "✗ שגיאת תחביר — שוחזר"; exit 1; }

systemctl restart zovex-bot
sleep 8
if curl -fsS -m 10 -o /dev/null http://127.0.0.1:8000/ping 2>/dev/null; then
  echo "✓ ההגנה הותקנה. מצב נוכחי:"
  curl -s http://127.0.0.1:8000/guard/stats | head -c 400; echo
  echo
  echo "האתר עדיין לא מוגן בפועל — זה מצב monitor. להפעלה מלאה:"
  echo "  curl -s -X POST http://127.0.0.1:8000/admin/guard \\"
  echo "    -H 'Content-Type: application/json' \\"
  echo "    -d '{\"password\":\"<סיסמת הפאנל>\",\"mode\":{\"web\":\"enforce\"}}'"
else
  cp "$T/main.py.before" "$DIR/main.py"
  rm -f "$DIR/zv_guard.py"
  systemctl restart zovex-bot
  echo "✗ השרת לא ענה אחרי ההפעלה — שוחזר"
  exit 1
fi
