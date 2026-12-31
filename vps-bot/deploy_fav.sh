#!/usr/bin/env bash
# ZOVEX · אתר v26: לב בדף סדרה (מועדפים). כולל גם את מחיקת ההיסטוריה (v25) ואת תיקוני הנגן למחשב (v24).
# מחליף רק את קובץ ה-JS של האתר וההפניה אליו. אם חסרה בשרת תמיכה במחיקה, מוסיף אותה
# עם גיבוי ושואל לפני הפעלה מחדש של הבוט.
#   sudo ZOVEX_REF=<SHA> bash deploy_fav.sh [--check|--rollback]
set -u
NEW=index-kBI1myDY.js; SUM=321729a4ca1386ed5a51f3cfa7648ff9015fcd3dc694a013a40117acd4578734
OLDS="index-s6UcOYal.js index-DLXLgSZW.js index-Dv1PAP60.js"   # v25, v24, v23
SITE="${SITE_DIR:-/opt/zovex-site}"; URL="${SITE_URL:-https://zovex.duckdns.org}"; API="${API_URL:-http://127.0.0.1:8000}"
BOT="${BOT_DIR:-/opt/zovex-bot}"; MEM="$SITE/assets/.before-v26"
die() { echo "❌ $*" >&2; exit 1; }
[ -f "$SITE/index.html" ] || die "$SITE לא קיים — זה לא שרת ההזרמה"
RAW="${RAW_URL:-https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:-}/vps-bot}"

swap() {   # swap <מ> <אל>, בכל דפי האתר
  grep -rlZ --include='*.html' -- "$1" "$SITE" | xargs -0 -r sed -i "s/$1/$2/g"
  chown --reference="$SITE/index.html" "$SITE/assets/$2" 2>/dev/null
  ! grep -rq --include='*.html' -- "$1" "$SITE"
}
live() { curl -ks -m 20 "$URL/" | grep -q "$1" && [ "$(curl -ks -m 40 "$URL/assets/$1" | sha256sum | cut -d' ' -f1)" = "$(sha256sum < "$SITE/assets/$1" | cut -d' ' -f1)" ]; }
# בקשת מחיקה בלי מזהה משתמש לא מוחקת כלום: 422 = הנתיב קיים, 404/405 = אין כזה
can() { local p c; for p in /api/history /api/history/x /api/progress/x; do c=$(curl -s -m 10 -o /dev/null -w '%{http_code}' -X DELETE "$API$p"); [ "$c" = 422 ] || { echo "$c"; return 1; }; done; }
ping() { local i; for i in $(seq 1 60); do curl -fs -m 3 -o /dev/null "$API/ping" && return 0; sleep 2; done; return 1; }

CUR=other; grep -q "$NEW" "$SITE/index.html" && CUR="$NEW"; for o in $OLDS; do grep -q "$o" "$SITE/index.html" && CUR=$o; done
case "${1:-}" in
  --check) echo "באתר: $CUR · החדש: $NEW"; can >/dev/null && echo "השרת תומך במחיקה" || echo "השרת עוד לא תומך במחיקה"; exit 0;;
  --rollback)
    [ "$CUR" = "$NEW" ] || die "הגרסה הזו לא מותקנת, אין מה להחזיר"
    B=$(cat "$MEM" 2>/dev/null); [ -n "$B" ] && [ -s "$SITE/assets/$B" ] || die "הקובץ הקודם חסר"
    swap "$NEW" "$B" && live "$B" && echo "✅ חזר לגרסה הקודמת" || die "האתר לא עונה כמצופה"; exit 0;;
esac
[ "$CUR" = other ] && die "באתר יש גרסה אחרת ממה שציפיתי — לא נגעתי בכלום. שלח לי את השורה: $(grep -o 'assets/index-[^"]*' "$SITE/index.html" | tr '\n' ' ')"
[ -n "${ZOVEX_REF:-}${RAW_URL:-}" ] || die "חסר ZOVEX_REF"
T=$(mktemp -d) || die "אין מקום לקובץ זמני"; trap 'rm -rf "$T"' EXIT

echo "① בודק אם השרת תומך במחיקה"
if C=$(can); then echo "   ✅ כן, אין צורך בהפעלה מחדש"
else
  case "$C" in 404|405) ;; *) die "השרת ענה $C ולא הצלחתי לבדוק — לא נגעתי בכלום. שלח לי את הפלט";; esac
  curl -fsSL -m 30 "$RAW/fix_history_delete.py" -o "$T/f.py" || die "ההורדה נכשלה — לא נגעתי בכלום"
  export MAIN_PY="$BOT/main.py"; python3 -W ignore "$T/f.py" --check >/dev/null || die "אי אפשר להוסיף את התמיכה לשרת — לא נגעתי בכלום"
  echo "   חסרה. צריך להוסיף אותה ולהפעיל מחדש את הבוט: הצפיות ייעצרו לרגע, והבוטים חוזרים תוך כמה דקות."
  printf "   להמשיך עכשיו? [y = כן / Enter = לא] "; read -r A
  [ "$A" = y ] || [ "$A" = Y ] || { echo "לא שיניתי כלום. אפשר להריץ שוב מתי שנוח."; exit 0; }
  cp -p "$MAIN_PY" "$T/main.bak" && python3 -W ignore "$T/f.py" >/dev/null || die "ההוספה נכשלה"
  systemctl restart zovex-bot; sleep 3
  if ping && can >/dev/null; then echo "   ✅ השרת תומך במחיקה"
  else cp -p "$T/main.bak" "$MAIN_PY"; systemctl restart zovex-bot; sleep 3; ping && die "השרת לא קיבל את השינוי, והחזרתי אותו לקדמותו. שלח לי את הפלט" || die "השרת לא עונה גם אחרי ההחזרה! שלח לי: journalctl -u zovex-bot -n 40"; fi
fi
[ "$CUR" = "$NEW" ] && { echo "✅ האתר כבר מעודכן"; exit 0; }

echo "② מעדכן את האתר"
curl -fsSL -m 90 "$RAW/site-v26-fav.js" -o "$T/s.js" || die "ההורדה נכשלה — האתר לא השתנה"
[ "$(sha256sum < "$T/s.js" | cut -d' ' -f1)" = "$SUM" ] || die "הקובץ ירד פגום — האתר לא השתנה"
[ -s "$SITE/assets/$CUR" ] || die "קובץ האתר הנוכחי חסר — האתר לא השתנה"
install -m 644 "$T/s.js" "$SITE/assets/$NEW" && echo "$CUR" > "$MEM" || die "ההעתקה נכשלה"
if swap "$CUR" "$NEW" && live "$NEW"; then
  echo "✅ מותקן. ברענון הבא של האתר הלב יופיע בדף של כל סדרה (במחשב: Ctrl+F5)."; echo "   לחזרה: sudo bash $0 --rollback"
else swap "$NEW" "$CUR"; die "הבדיקה נכשלה, החזרתי את הקודם. שלח לי את הפלט."; fi
