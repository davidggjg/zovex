#!/usr/bin/env bash
# ZOVEX · מפתח גיבוי ל-TMDB + פוסטרים מ-TMDB בפתיח של האתר.
#   sudo ZOVEX_REF=<SHA> bash deploy_tmdb_wall.sh [--key | --rollback]
#   --key        רק להוסיף/להחליף מפתח גיבוי (בלי הפעלה מחדש)
set -u
DIR=/opt/zovex-bot; LIVE=$DIR/main.py; SVC=zovex-bot; API=http://127.0.0.1:8000
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
T=$(mktemp -d /tmp/tm_XXXX); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
wait_up(){ for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
for f in fix_tmdb_backup.py zv_tmdb.py deploy_site_wall.sh; do
  curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "הורדה נכשלה ($f)"
done
if [ "${1:-}" = "--rollback" ]; then
  bash "$T/deploy_site_wall.sh" --rollback
  MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_tmdb_backup.py" --revert
  systemctl restart $SVC; wait_up && echo "✅ שוחזר"; exit 0
fi

# תיקיית הנתונים, כמו ש-main.py קורא אותה
PID=$(systemctl show -p MainPID --value $SVC)
DATA=""; [ "${PID:-0}" != 0 ] && DATA=$(tr '\0' '\n' < /proc/$PID/environ 2>/dev/null | sed -n 's/^DATA_DIR=//p' | head -1)
[ -n "$DATA" ] || DATA=$(sed -n 's/^DATA_DIR=["'\'']\?\([^"'\'']*\).*/\1/p' $DIR/.env 2>/dev/null | head -1)
[ -n "$DATA" ] || DATA=$DIR/data
[ -d "$DATA" ] || die "לא מצאתי את תיקיית הנתונים — שום דבר לא השתנה"
CFG=$DATA/tmdb_keys.json

ask_key(){
  echo "הדבק את מפתח הגיבוי של TMDB ולחץ Enter (לא יוצג על המסך)."
  echo "צריך את הקצר — API Key, ‏32 תווים. אין לך עדיין? פשוט Enter כדי לדלג."
  read -r -s K < /dev/tty; echo
  K=$(printf %s "$K" | tr -d '[:space:]')
  [ -n "$K" ] || { echo "· דילגתי. אפשר להוסיף אחר כך עם --key"; return 0; }
  printf %s "$K" | CFG=$CFG "$PY" -c '
import sys, os, json, re, urllib.request, urllib.error
k = sys.stdin.read()
if not re.fullmatch(r"[0-9a-fA-F]{32}", k): sys.exit("❌ זה לא המפתח הנכון. צריך את API Key הקצר (32 תווים), לא את ה-Token הארוך")
try: urllib.request.urlopen("https://api.themoviedb.org/3/configuration?api_key=" + k, timeout=20).read()
except urllib.error.HTTPError as e: sys.exit("❌ TMDB לא קיבל את המפתח (%d)" % e.code)
except Exception: sys.exit("❌ אין תשובה מ-TMDB, נסה שוב")
fd = os.open(os.environ["CFG"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f: json.dump([k], f)
print("✓ מפתח הגיבוי תקין ונשמר")' || return 1
  chown --reference="$DATA" "$CFG"
}
if [ "${1:-}" = "--key" ]; then ask_key; exit $?; fi

"$PY" -m py_compile "$T/zv_tmdb.py" || die "הקובץ פגום — שום דבר לא השתנה"
MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_tmdb_backup.py" --check || die "לא הוחל — שום דבר לא השתנה"
[ -s "$CFG" ] && echo "✓ כבר יש מפתח גיבוי" || ask_key || echo "· ממשיך בלי מפתח גיבוי. אפשר להוסיף אחר כך עם --key"
install -m 644 "$T/zv_tmdb.py" $DIR/zv_tmdb.py; chown --reference=$LIVE $DIR/zv_tmdb.py
MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_tmdb_backup.py" || die "השרת לא עודכן"
echo
read -r -p "להפעיל את השרת מחדש עכשיו? [y = כן / Enter = אחר כך] " ans < /dev/tty
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  systemctl restart $SVC || die "restart נכשל"
  if ! wait_up; then
    echo "⚠️ /ping לא ענה — משחזר"
    MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_tmdb_backup.py" --revert
    systemctl restart $SVC; die "שוחזר לגרסה הקודמת"
  fi
  sleep 6
  "$PY" - "$DATA/tmdb_wall.json" <<'P'
import json, sys
try: print("✓ פוסטרים מ-TMDB:", len(json.load(open(sys.argv[1], encoding="utf-8"))["list"]))
except Exception: print("⚠️ עוד אין פוסטרים מ-TMDB — בינתיים יוצגו פוסטרים מהקטלוג")
P
fi
echo; echo "── עכשיו האתר ──"
ZOVEX_REF=$REF bash "$T/deploy_site_wall.sh"
