#!/usr/bin/env bash
# ZOVEX · שרת ההזרמה: בודק מה מהעדכונים של 31.12–1.1 עוד לא מותקן, ומתקין רק אותו. אפשר להריץ שוב.
#   sudo ZOVEX_REF=<SHA> bash catchup.sh
set -u
export ZOVEX_REF="${ZOVEX_REF:?חסר ZOVEX_REF}"
DIR=${ZV_DIR:-/opt/zovex-bot}; SITE=${SITE_DIR:-/opt/zovex-site}
RAW="${RAW_URL:-https://raw.githubusercontent.com/davidggjg/zovex/$ZOVEX_REF/vps-bot}"
[ -f "$DIR/main.py" ] && [ -f "$SITE/index.html" ] || { echo "❌ זה לא שרת ההזרמה. לא נגעתי בכלום"; exit 1; }
if P=$(pgrep -f '/fix_names_en\.py') && [ -n "$P" ]; then echo "⏳ תיקון הכתובות עוד רץ. לחכות שיסתיים, לענות לו y, ואז להריץ את זה שוב. לא נגעתי בכלום"; exit 1; fi
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
for f in deploy_fav.sh fix_cats.sh deploy_search_bot.sh zv_search_bot.py zv_search_index.py fix_names_en.py; do
  curl -fsSL -m 60 "$RAW/$f" -o "$T/$f" || { echo "❌ ההורדה נכשלה ($f). לא נגעתי בכלום"; exit 1; }
done
SUM=(); step(){ echo; echo "━━ $1"; }; note(){ SUM+=("$1"); }

step "1 · האתר: לב לסדרות ומחיקת היסטוריה"
if grep -q index-kBI1myDY.js "$SITE/index.html"; then echo "כבר מותקן"; note "✅ האתר"
else bash "$T/deploy_fav.sh"; grep -q index-kBI1myDY.js "$SITE/index.html" && note "✅ האתר" || note "⚠️ האתר לא עודכן"; fi

step "2 · סידור הקטגוריות והשידורים"
bash "$T/fix_cats.sh" && note "✅ הקטגוריות: השלב רץ (התוצאה למעלה)" || note "⚠️ הקטגוריות לא סודרו"

step "3 · בוט החיפוש: כל משתמש מקבל רק את מה שהוא ביקש"
if [ ! -f "$DIR/zv_search_bot.py" ]; then echo "הבוט לא מותקן בשרת הזה, מדלג"; note "➖ בוט החיפוש לא מותקן"
elif cmp -s "$T/zv_search_bot.py" "$DIR/zv_search_bot.py" && cmp -s "$T/zv_search_index.py" "$DIR/zv_search_index.py"; then
  echo "הקובץ כבר מעודכן"; ON=$(systemctl show -p ActiveEnterTimestamp --value zovex-bot); ON=$(date -d "$ON" +%s 2>/dev/null || echo 0)
  [ "$ON" -ge "$(stat -c %Y "$DIR/zv_search_bot.py")" ] && note "✅ בוט החיפוש" || { echo "אבל השרת לא הופעל מחדש מאז"; note "⏳ בוט החיפוש יתעדכן בהפעלה הבאה של השרת"; }
else bash "$T/deploy_search_bot.sh" && note "✅ בוט החיפוש (אם לא אישרת הפעלה מחדש, יתחיל בהפעלה הבאה)" || note "⚠️ בוט החיפוש לא עודכן"; fi

step "4 · הכתובות באנגלית"
if [ -n "$(find "$DIR/names_backups" -name '*.json' -newermt '2027-01-01' 2>/dev/null)" ]; then echo "כבר נשמר"; note "✅ הכתובות"
else echo "עוד לא נשמר. מפעיל ברקע, ונשמר לבד בסוף"; install -m 644 "$T/fix_names_en.py" ~/zv-names.py; python3 ~/zv-names.py --bg && note "⏳ הכתובות רצות ברקע" || note "⚠️ הכתובות לא התחילו"; fi

echo; echo "━━ סיכום"; printf '%s\n' "${SUM[@]}"
