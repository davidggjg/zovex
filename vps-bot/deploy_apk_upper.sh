#!/usr/bin/env bash
# ZOVEX · ב-/app/version השדה apk (ורק הוא) מתחיל ב-HTTPS:// באותיות גדולות. [apk_upper]
# ב-1.0.107 מנהל ההורדות של אנדרואיד מוחק את הקובץ לפני ההתקנה. הוא מסרב לסכמה באותיות
# גדולות, ואז האפליקציה עוברת להורדה פנימית. url, source_url ו-/app/apk לא משתנים.
#   sudo bash deploy_apk_upper.sh              # מתקין ושואל אם להפעיל מחדש
#   sudo bash deploy_apk_upper.sh --rollback   # מחזיר לקודם
set -u
DIR=${ZV_DIR:-/opt/zovex-bot}; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
patch(){ "$PY" -W ignore - "$LIVE" "$1" <<'PYEOF'
import os, py_compile, shutil, sys
P, mode = sys.argv[1:3]
A = '    v["apk"] = f"{STREAM_PUBLIC_BASE}/app/apk"\n'
B = A + '    v["apk"] = v["apk"].replace("https://", "HTTPS://", 1)   # [apk_upper] 1.0.107: עוקף את מנהל ההורדות\n'
s = open(P, encoding="utf-8").read()
on = "[apk_upper]" in s
if on == (mode == "on"): print("✅ כבר במצב הזה"); sys.exit(0)
a, b = (A, B) if mode == "on" else (B, A)
if s.count(a) != 1: sys.exit("❌ הקוד שונה מהצפוי — לא נגעתי בכלום")
tmp = P + ".tmp_apk.py"
open(tmp, "w", encoding="utf-8").write(s.replace(a, b))
try: py_compile.compile(tmp, cfile=tmp + "c", doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
os.remove(tmp + "c")
if mode == "on": shutil.copy2(P, P + ".bak_apk_upper")
shutil.copymode(P, tmp); os.replace(tmp, P)
print("✅ תוקן" if mode == "on" else "↩️ הוסר")
PYEOF
}
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$LIVE" ] || die "לא נמצא $LIVE — זה לא שרת ההזרמה"
[ "${1:-}" != --patch-only ] || { patch "${2:-on}"; exit; }
if [ "${1:-}" = "--rollback" ]; then
  patch off || die "לא הוסר"
  systemctl restart $SVC; wait_up || die "/ping לא ענה: journalctl -u $SVC -n 30"
  echo "✅ הוחזר לקודם"; exit 0
fi
BEFORE=$(curl -fsS -m 10 $API/app/version) || die "/app/version לא עונה — לא נגעתי בכלום"
patch on || die "לא הותקן — שום דבר לא השתנה"
echo; echo "ההפעלה מחדש עוצרת לרגע את הצפיות, והבוטים חוזרים תוך כמה דקות. ייבוא שרץ עכשיו ייעצר."
read -r -p "להפעיל מחדש עכשיו? [y = כן / Enter = אחר כך] " a < /dev/tty
[ "$a" = y ] || [ "$a" = Y ] || { echo "✅ מותקן ומחכה. ייכנס לפעולה בהפעלה הבאה: sudo systemctl restart $SVC"; exit 0; }
systemctl restart $SVC
if ! wait_up || ! AFTER=$(curl -fsS -m 10 $API/app/version) || ! B="$BEFORE" A="$AFTER" "$PY" -c '
import json, os
b, a = json.loads(os.environ["B"]), json.loads(os.environ["A"])
assert a.pop("apk").startswith("HTTPS://"); b.pop("apk"); b.pop("size", 0); a.pop("size", 0); assert a == b'; then
  echo "⚠️ לא כמו שצריך — מחזיר לקודם"; patch off; systemctl restart $SVC; wait_up; die "הוחזר לגרסה הקודמת"
fi
echo "✅ פעיל. רק השדה apk השתנה:"; echo "$AFTER"
