#!/usr/bin/env bash
# ZOVEX · בוט חיפוש אישי: מחפש בכל הקבוצות של כל החשבונות ושולח לפי הסדר.
#   sudo ZOVEX_OWNER=<ID> ZOVEX_REF=<SHA> bash deploy_search_bot.sh [--previous|--rollback]
#   --previous = חזרה לגרסת הבוט שהייתה לפני ההתקנה · --rollback = הסרת הבוט
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/sb_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
if [ "${1:-}" = "--previous" ]; then
  [ -f $DIR/zv_search_bot.py.bak ] || die "אין גרסה קודמת שמורה"
  cp -p $DIR/zv_search_bot.py.bak $DIR/zv_search_bot.py
  systemctl restart $SVC; wait_up && echo "✅ חזר לגרסה הקודמת"; exit 0
fi
for f in fix_search_bot.py zv_search_bot.py zv_search_index.py; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_search_bot.py" --revert
  systemctl restart $SVC; wait_up && echo "✅ הבוט הוסר"; exit 0
fi
"$PY" -m py_compile "$T/zv_search_bot.py" "$T/zv_search_index.py" || die "הקובץ פגום — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_search_bot.py" --check || die "לא הוחל — שום דבר לא השתנה"

# תיקיית הנתונים האמיתית — מתוך הגדרות השירות, כמו ש-main.py קורא אותה
PID=$(systemctl show -p MainPID --value $SVC)
DATA=""; [ "${PID:-0}" != 0 ] && DATA=$(tr '\0' '\n' < /proc/$PID/environ 2>/dev/null | sed -n 's/^DATA_DIR=//p' | head -1)
[ -n "$DATA" ] || DATA=$(sed -n 's/^DATA_DIR=["'\'']\?\([^"'\'']*\).*/\1/p' $DIR/.env 2>/dev/null | head -1)
[ -n "$DATA" ] || DATA=$("$PY" -W ignore - "$LIVE" <<'P'
import re, sys
m = re.search(r'^DATA_DIR\s*=.*?environ\.get\(\s*"DATA_DIR"\s*,\s*"([^"]+)"', open(sys.argv[1], encoding="utf-8").read(), re.M)
print(m[1] if m else "")
P
)
[ -d "$DATA" ] || die "לא מצאתי את תיקיית הנתונים — שום דבר לא השתנה. שלח לי את השורה הזו"
CFG=$DATA/search_bot.json
if [ ! -s "$CFG" ]; then
  case "${ZOVEX_OWNER:-}" in ''|*[!0-9]*) die "חסר ZOVEX_OWNER (המזהה שלך)";; esac
  echo "הדבק את הטוקן של הבוט החדש מ-@BotFather ולחץ Enter (לא יוצג על המסך):"
  read -r -s TOK < /dev/tty; echo
  TOK=$(printf %s "$TOK" | tr -d '[:space:]')
  grep -qF -- "$TOK" $DIR/stream_bots.txt $DIR/.env 2>/dev/null && [ -n "$TOK" ] && die "הבוט הזה כבר בשימוש במערכת. צריך בוט חדש"
  printf %s "$TOK" | OWNER=$ZOVEX_OWNER CFG=$CFG "$PY" -c '
import sys, os, json, re, urllib.request
t = sys.stdin.read()
if not re.fullmatch(r"\d+:[\w-]{30,}", t): sys.exit("❌ זה לא נראה כמו טוקן")
try: me = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{t}/getMe", timeout=20))["result"]
except Exception: sys.exit("❌ טלגרם לא קיבל את הטוקן")
fd = os.open(os.environ["CFG"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump({"token": t, "owner": int(os.environ["OWNER"])}, f)
print("✓ הבוט: @" + me["username"])' || die "לא הותקן — שום דבר לא השתנה"
  chown --reference="$DATA" "$CFG"
fi
OLD=""; if [ -f $DIR/zv_search_bot.py ] && grep -q "fix_search_bot" $LIVE; then
  OLD=1; cmp -s "$T/zv_search_bot.py" $DIR/zv_search_bot.py || cp -p $DIR/zv_search_bot.py $DIR/zv_search_bot.py.bak
fi
"$PY" -c "import sqlite3; sqlite3.connect(':memory:').execute('create virtual table t using fts5(a)')" 2>/dev/null \
  || echo "⚠️ חסרה בשרת תמיכה ברשימה מהירה. הבוט יעבוד, אבל לאט כמו קודם. שלח לי את השורה הזו"
for f in zv_search_index.py zv_search_bot.py; do
  install -m 644 "$T/$f" $DIR/$f; chown --reference=$LIVE $DIR/$f
done
MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_search_bot.py" || die "השרת לא עודכן"
echo
echo "עובד רק אחרי הפעלה מחדש (גיבוי הערוצים ימשיך מאותה נקודה)."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    if [ -n "$OLD" ] && [ -f $DIR/zv_search_bot.py.bak ]; then cp -p $DIR/zv_search_bot.py.bak $DIR/zv_search_bot.py
    else MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_search_bot.py" --revert; fi
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  sleep 8
  journalctl -u $SVC --since "-3 min" --no-pager -o cat | grep -aE "search_(bot|index)" | tail -4
  echo "✅ השרת פעיל. הרשימה נבנית לבד ברקע. שלח לבוט /status כדי לראות כמה הושלם"
else
  echo "✅ מוחל ומחכה להפעלה הבאה"
fi
