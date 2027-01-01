#!/usr/bin/env bash
# ZOVEX · השוואת קטגוריות מול TMDB. רץ ברקע ומציג את ההתקדמות: סגירת הטרמינל או Ctrl+C לא עוצרים אותו.
#   sudo ZOVEX_REF=<SHA> bash cat_check.sh      הרצה חוזרת מציגה את התוצאה
set -u
RAW="${RAW_URL:-https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:?חסר ZOVEX_REF}/vps-bot}"; D=~/zv-cat; LOG=$D/log
mkdir -p "$D"; P=$(cat "$D/pid" 2>/dev/null)
if [ -z "$P" ] || ! grep -qa cat_check "/proc/$P/cmdline" 2>/dev/null; then
  for f in cat_check.py zv_cats.py fix_names_en.py; do curl -fsSL -m 40 "$RAW/$f" -o "$D/$f" || { echo "❌ ההורדה נכשלה ($f)"; exit 1; }; done
  setsid nohup nice python3 "$D/cat_check.py" > "$LOG" 2>&1 < /dev/null & P=$!; echo $P > "$D/pid"
fi
tail -n +1 --pid="$P" -f "$LOG"
