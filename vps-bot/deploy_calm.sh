#!/usr/bin/env bash
# ZOVEX · פחות עומס על השרת + תפיסת קפיאות (zv_calm).   sudo bash deploy_calm.sh [--rollback]
set -u
DIR=${ZV_DIR:-/opt/zovex-bot}; LIVE=$DIR/main.py; SVC=zovex-bot; API=${ZV_API:-http://127.0.0.1:8000}; W=${ZV_WAIT:-60}
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:?חסר ZOVEX_REF}"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
up(){ for _ in $(seq 1 ${ZV_TRIES:-60}); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 2; done; return 1; }
opens(){ journalctl -u $SVC --since "-$1 seconds" --no-pager -o cat 2>/dev/null | grep -c "Connecting to"; }
undo(){ MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_calm.py" --revert && systemctl restart $SVC; }
for f in fix_calm.py zv_calm.py; do curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה, שום דבר לא השתנה"; done
if [ "${1:-}" = "--rollback" ]; then undo && up && echo "✅ הוסר, השרת פעיל"; exit; fi
"$PY" -m py_compile "$T/zv_calm.py" && MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_calm.py" --check || die "לא מתאים, שום דבר לא השתנה"
B=$(opens 60); echo "לפני: $B חיבורים לטלגרם נפתחו בדקה האחרונה"
echo "מפתחות: $(curl -s -m 5 $API/media-auth/stats | cut -c1-200)"
echo; echo "ההתקנה צריכה הפעלה מחדש: האתר יורד לכדקה, והורדות לטלגרם שרצות עכשיו ייעצרו."
read -r -p "להתקין ולהפעיל מחדש? [y = כן / Enter = לא] " a < "${ZV_TTY:-/dev/tty}"
[ "$a" = y ] || [ "$a" = Y ] || { echo "לא שיניתי כלום."; exit 0; }
[ -f $DIR/zv_calm.py ] && cp -p $DIR/zv_calm.py $DIR/zv_calm.py.bak
install -m 644 "$T/zv_calm.py" $DIR/zv_calm.py; chown --reference=$LIVE $DIR/zv_calm.py
MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_calm.py" || die "main.py לא עודכן"
echo "מפעיל מחדש…"; systemctl restart $SVC
if ! up || ! curl -fsS -m 5 "$API/debug/calm" >/dev/null 2>&1; then echo "⚠️ לא עלה כמו שצריך, מחזיר את הקודם"; undo; up; die "הוחזר לגרסה הקודמת. שלח לי את זה"; fi
echo "✅ השרת עלה. מחכה שהבוטים יתחברו ומודד…"; sleep $((W*2)); bad=0
for _ in 1 2 3 4 5; do curl -fsS -m 5 "$API/ping" >/dev/null 2>&1 || bad=$((bad+1)); sleep 1; done
[ $bad -ge 3 ] && { echo "⚠️ לא יציב, מחזיר את הקודם"; undo; up; die "הוחזר לגרסה הקודמת. שלח לי את זה"; }
echo "אחרי: $(opens 60) חיבורים בדקה (לפני: $B)"
echo "מצב: $(curl -s -m 5 $API/debug/calm)"
echo "מפתחות: $(curl -s -m 5 $API/media-auth/stats | cut -c1-200)"
echo "✅ הותקן. לביטול: אותה פקודה עם --rollback בסוף"
