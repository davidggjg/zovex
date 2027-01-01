#!/usr/bin/env bash
# ZOVEX · הייבוא החדש בתוך הפאנל, במקום הישן.   sudo ZOVEX_REF=<sha> bash deploy_import2.sh [--rollback]
set -u
DIR=${ZV_DIR:-/opt/zovex-bot}; LIVE=$DIR/main.py; SVC=zovex-bot; API=${ZV_API:-http://127.0.0.1:8000}; TO=${ZV_TO:-/opt/zovex-import}; BIN=${ZV_BIN:-/usr/local/bin/zvimport}
PY=$DIR/venv_k/bin/python; [ -x "$PY" ] || PY=$DIR/venv/bin/python; [ -x "$PY" ] || PY=python3
REF="${ZOVEX_REF:?חסר ZOVEX_REF}"; T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*" >&2; exit 1; }
up(){ for _ in $(seq 1 ${ZV_TRIES:-60}); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 2; done; return 1; }
works(){ [ "$(curl -s -m 10 -o /dev/null -w '%{http_code}' -H 'content-type: application/json' -d '{"password":"-"}' "$API/import/v2")" = 401 ]; }
patch(){ MAIN_PY=$LIVE "$PY" -W ignore "$T/fix_import2.py" "$@"; }
busy(){ case "$(systemctl show -p ActiveState --value zovex-import 2>/dev/null)" in active|activating|deactivating) return 0;; esac; return 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$LIVE" ] && [ -f "$DIR/admin.html" ] || die "זה לא שרת ההזרמה"
for f in fix_import2.py zv_import_api.py zv_import_panel.html zv_import.py fix_names_en.py zv_cats.py zv_search_bot.py; do
  curl -fsSL --retry 3 "https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot/$f" -o "$T/$f" || die "ההורדה נכשלה, שום דבר לא השתנה"; done
if [ "${1:-}" = "--rollback" ]; then patch --revert && systemctl restart $SVC && up && echo "✅ הוסר, השרת פעיל"; exit; fi
U=$(systemctl show -p User --value $SVC); [ -z "$U" ] || [ "$U" = root ] || die "הבוט רץ כמשתמש $U ולא יכול להפעיל שירות נפרד. לא שיניתי כלום, שלח לי את השורה הזו"
command -v systemd-run >/dev/null || die "חסר systemd-run. לא שיניתי כלום"
busy && die "הייבוא רץ עכשיו. קודם: zvimport --stop"
"$PY" -W ignore -c 'import ast,sys; [ast.parse(open(f,encoding="utf-8").read()) for f in sys.argv[1:]]' "$T"/*.py && "$PY" -c 'import pyrogram' && patch --check || die "לא מתאים, שום דבר לא השתנה"
echo; echo "ההתקנה צריכה הפעלה מחדש אחת: האתר יורד לכדקה, והורדות לטלגרם שרצות עכשיו ייעצרו."
read -r -p "להתקין ולהפעיל מחדש? [y = כן / Enter = לא] " a < "${ZV_TTY:-/dev/tty}"
[ "$a" = y ] || [ "$a" = Y ] || { echo "לא שיניתי כלום."; exit 0; }
mkdir -p "$TO" && (cd "$T" && install -m 644 zv_import.py fix_names_en.py zv_cats.py zv_search_bot.py "$TO/") || die "לא הצלחתי להתקין את הכלי"
printf '#!/bin/sh\n[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"\nexec "%s" -W ignore "%s/zv_import.py" "$@"\n' "$PY" "$TO" > "$BIN" && chmod 755 "$BIN"
install -m 644 "$T/zv_import_api.py" $DIR/ && chown --reference=$LIVE $DIR/zv_import_api.py || die "לא הצלחתי להתקין"
patch || die "לא הותקן, שום דבר לא השתנה"
echo "מפעיל מחדש…"; systemctl restart $SVC
if ! up || ! works; then echo "⚠️ לא עלה כמו שצריך, מחזיר את הקודם"; patch --revert; systemctl restart $SVC; up; die "הוחזר לגרסה הקודמת. שלח לי את זה"; fi
echo "✅ מוכן. בפאנל: לרענן את הדף, ולהיכנס לטאב «ייבוא ממאגר»"
