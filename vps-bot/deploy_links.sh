#!/usr/bin/env bash
# ZOVEX · קישורים: כתובת באנגלית אמיתית מ-TMDB, ותמונה רחבה 16:9 בשיתוף.
#   sudo ZOVEX_REF=<SHA> bash deploy_links.sh              # פאנל + תמונה רחבה + תיקון הכתובות הקיימות (שואל לפני כל שינוי גדול)
#   sudo ZOVEX_REF=<SHA> bash deploy_links.sh --rollback   # מסיר את הפאנל והתמונה. הכתובות: python3 ~/zv-names.py --undo
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
DIR=${ZV_DIR:-/opt/zovex-bot}; LIVE=$DIR/main.py; PANEL=$DIR/admin.html; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$LIVE" ] && [ -f "$PANEL" ] || die "לא נמצא $DIR — זה לא שרת ההזרמה"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
for f in fix_og_wide.py fix_panel_en_slug.py fix_names_en.py; do
  curl -fsSL "$RAW/$f" -o "$T/$f" && "$PY" -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$T/$f" || die "ההורדה של $f נכשלה — לא נגעתי בכלום"
done
og(){ "$PY" -W ignore "$T/fix_og_wide.py" "$LIVE" "$@"; }
if [ "${1:-}" = "--rollback" ]; then
  "$PY" "$T/fix_panel_en_slug.py" "$PANEL" --revert || die "הפאנל לא הוחזר"
  og --revert || die "התמונה הרחבה לא הוסרה"
  systemctl restart $SVC; wait_up || die "/ping לא ענה: journalctl -u $SVC -n 30"
  echo "✅ הוסר. להחזיר גם את הכתובות: sudo python3 ~/zv-names.py --undo"; exit 0
fi

echo "① פאנל"; "$PY" "$T/fix_panel_en_slug.py" "$PANEL" || die "הפאנל לא השתנה"
echo "② תמונה רחבה בשיתוף"
HAD=0; og --check >/dev/null 2>&1 && HAD=1
og || die "התמונה הרחבה לא הותקנה. הפאנל כן"
if [ "$HAD" = 0 ]; then
  echo "ההפעלה מחדש עוצרת לרגע את הצפיות, והבוטים חוזרים תוך כמה דקות. ייבוא שרץ עכשיו ייעצר."
  read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " a < /dev/tty
  if [ "$a" = y ] || [ "$a" = Y ]; then
    systemctl restart $SVC
    if ! wait_up || ! curl -fsS -m 20 -H "X-Orig-URI: /" "$API/og-render" >/dev/null; then
      echo "⚠️ לא עלה כמו שצריך — מחזיר לקודם"; og --revert; systemctl restart $SVC; wait_up; die "התמונה הרחבה הוסרה, השרת כמו קודם"
    fi
    echo "✅ פעיל"
  else echo "מותקן ומחכה להפעלה הבאה: sudo systemctl restart $SVC"; fi
fi
echo; echo "③ כתובות קיימות: בודק מול TMDB, עוד לא משנה כלום"
install -m 644 "$T/fix_names_en.py" ~/zv-names.py
python3 ~/zv-names.py < /dev/tty
