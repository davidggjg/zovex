#!/usr/bin/env bash
# ZOVEX · סידור קטגוריות.  sudo ZOVEX_REF=<SHA> bash fix_cats.sh [--undo]      אין הפעלה מחדש
set -u
RAW="${RAW_URL:-https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:?חסר ZOVEX_REF}/vps-bot}"; T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
for f in fix_cats.py cats_fix.json zv_cats.py fix_names_en.py; do curl -fsSL -m 40 "$RAW/$f" -o "$T/$f" || { echo "❌ ההורדה נכשלה ($f). לא שיניתי כלום"; exit 1; }; done
python3 "$T/fix_cats.py" "$@"
