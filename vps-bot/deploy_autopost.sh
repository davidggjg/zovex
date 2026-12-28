#!/usr/bin/env bash
# ZOVEX · העברה אוטומטית לערוץ: מודול בשרת וטאב בפאנל.
#   sudo ZOVEX_REF=<SHA> bash deploy_autopost.sh              # מתקין ושואל אם להפעיל מחדש
#   sudo ZOVEX_REF=<SHA> bash deploy_autopost.sh --rollback   # מסיר. ההגדרות ב-data נשארות
set -u
DIR=/opt/zovex-bot; SVC=zovex-bot; API=http://127.0.0.1:8000; MOD=$DIR/zv_autopost.py
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=python3
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$DIR/main.py" ] || die "לא נמצא $DIR/main.py"
[[ "${ZOVEX_REF:-}" =~ ^[0-9a-f]{40}$ ]] || die "חסר ZOVEX_REF עם SHA מלא"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
for f in fix_autopost.py zv_autopost.py panel_autopost.js; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$ZOVEX_REF/vps-bot/$f" -o "$T/$f" || die "ההורדה של $f נכשלה"
done
patch(){ "$PY" -W ignore "$T/fix_autopost.py" "$DIR" "$@"; }

if [ "${1:-}" = "--rollback" ]; then
  patch --revert || die "לא הוסר"
  systemctl restart $SVC; wait_up || die "/ping לא ענה: journalctl -u $SVC -n 30"
  rm -f "$MOD" "$MOD.bak"; echo "✅ הוסר"; exit 0
fi

patch --check || die "לא הותקן, שום דבר לא השתנה"
HAD=0; grep -qF '# [autopost]' "$DIR/main.py" && HAD=1    # עדכון של גרסה מותקנת: ביטול מחזיר אליה
"$PY" -c 'import ast,sys; ast.parse(open(sys.argv[1],encoding="utf-8").read())' "$T/zv_autopost.py" || die "הקובץ פגום"
rm -f "$MOD.bak"; [ -f "$MOD" ] && cp -p "$MOD" "$MOD.bak"
cp -p "$DIR/admin.html" "$T/admin.prev"
undo(){
  if [ "$HAD" = 1 ]; then cp -p "$T/admin.prev" "$DIR/admin.html"; else patch --revert; fi
  if [ -f "$MOD.bak" ]; then mv "$MOD.bak" "$MOD"; else rm -f "$MOD"; fi
}
install -m 644 "$T/zv_autopost.py" "$MOD"
patch || { undo >/dev/null; die "לא הותקן, שום דבר לא השתנה"; }
echo; echo "ההפעלה מחדש עוצרת לרגע את הצפיות, והבוטים חוזרים תוך כמה דקות. ייבוא שרץ עכשיו ייעצר."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " a < /dev/tty
[ "$a" = y ] || [ "$a" = Y ] || { echo "✅ מותקן ומחכה להפעלה הבאה: sudo systemctl restart $SVC"; exit 0; }
systemctl restart $SVC
# 422 = הנתיב קיים ודורש סיסמה. 404 = המודול לא נטען
if ! wait_up || [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{}' $API/panel/autopost)" != 422 ]; then
  echo "⚠️ לא עלה כמו שצריך, מחזיר לקודם"; undo; systemctl restart $SVC; wait_up; die "הוחזר לקודם. לפרטים: journalctl -u $SVC -n 80 | grep autopost"
fi
echo "✅ פעיל. בפאנל: רענון, ואז הטאב \"העברה אוטומטית\""
