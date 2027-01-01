#!/usr/bin/env bash
# ZOVEX · ייבוא ממאגר בתהליך נפרד. מתקין את הפקודה zvimport ופותח אותה. לא נוגע ב-main.py ולא מפעיל כלום מחדש.
set -u
REF=${ZOVEX_REF:?חסר ZOVEX_REF}; BOT=${ZV_DIR:-/opt/zovex-bot}; TO=${ZV_TO:-/opt/zovex-import}; BIN=${ZV_BIN:-/usr/local/bin/zvimport}
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$BOT/main.py" ] || die "זה לא שרת ההזרמה"
PY=; for v in venv_k venv; do [ -x "$BOT/$v/bin/python" ] && "$BOT/$v/bin/python" -c 'import pyrogram' 2>/dev/null && { PY=$BOT/$v/bin/python; break; }; done
[ -n "$PY" ] || die "לא מצאתי את סביבת הפייתון של הבוט"
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
for f in zv_import.py fix_names_en.py zv_cats.py zv_search_bot.py; do curl -fsSL --retry 3 "$RAW/$f" -o "$T/$f" || die "ההורדה נכשלה: $f"; done
"$PY" -W ignore -c 'import ast,sys; [ast.parse(open(f,encoding="utf-8").read()) for f in sys.argv[1:]]' "$T"/*.py || die "קובץ פגום"
mkdir -p "$TO" && install -m 644 "$T"/*.py "$TO/" || die "לא הצלחתי להתקין"
printf '#!/bin/sh\n[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"\nexec "%s" -W ignore "%s/zv_import.py" "$@"\n' "$PY" "$TO" > "$BIN" && chmod 755 "$BIN" || die "לא הצלחתי להתקין"
echo "✅ מותקן. מהיום מספיק לכתוב: zvimport"
rm -rf "$T"; trap - EXIT
[ "$#" -gt 0 ] || [ ! -r /dev/tty ] && exec "$BIN" "$@"
exec "$BIN" < /dev/tty
