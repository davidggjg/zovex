#!/usr/bin/env bash
# ZOVEX · אתר v24: הנגן במחשב — רווח ולחיצה עוצרים, קיצורי מקלדת, מחוון עוצמה.
# מחליף רק את קובץ ה-JS של האתר ואת ההפניה אליו בדפים. עמוד ההורדות, הבוט
# וכל שאר הקבצים לא נוגעים בהם, ואין הפעלה מחדש.
#   sudo ZOVEX_REF=<SHA> bash deploy_desk.sh [--check|--rollback]
set -u
SITE="${SITE_DIR:-/opt/zovex-site}"; URL="${SITE_URL:-https://zovex.duckdns.org}"
OLD=index-Dv1PAP60.js; NEW=index-DLXLgSZW.js
SUM=11626f9cd4af9d55e801ef65f7a5bbf7bec30b455e0e18d6a210854a330249ab
die() { echo "❌ $*" >&2; exit 1; }
[ -f "$SITE/index.html" ] || die "$SITE לא קיים — זה לא שרת ההזרמה"

# מחליף הפניה בכל דפי האתר: swap <מ> <אל>
swap() {
  grep -rlZ --include='*.html' -- "$1" "$SITE" | xargs -0 -r sed -i "s/$1/$2/g"
  chown --reference="$SITE/index.html" "$SITE/assets/$2" 2>/dev/null
  ! grep -rq --include='*.html' -- "$1" "$SITE"
}
live() { curl -ks -m 20 "$URL/" | grep -q "$1" && [ "$(curl -ks -m 40 "$URL/assets/$1" | sha256sum | cut -d' ' -f1)" = "$(sha256sum < "$SITE/assets/$1" | cut -d' ' -f1)" ]; }

if grep -q "$NEW" "$SITE/index.html"; then CUR=new; elif grep -q "$OLD" "$SITE/index.html"; then CUR=old; else CUR=other; fi
case "${1:-}" in
  --check) echo "מצב: $CUR (new = הגרסה הזו מותקנת)"; exit 0;;
  --rollback)
    [ "$CUR" = new ] || die "הגרסה הזו לא מותקנת, אין מה להחזיר"
    [ -s "$SITE/assets/$OLD" ] || die "הקובץ הקודם חסר"
    swap "$NEW" "$OLD" || die "ההחזרה לא הושלמה"
    live "$OLD" && echo "✅ חזר לנגן הקודם" || die "האתר לא עונה כמצופה"; exit 0;;
esac
[ "$CUR" = new ] && { echo "✅ כבר מותקן"; exit 0; }
[ "$CUR" = old ] || die "באתר יש גרסה אחרת ממה שציפיתי — לא נגעתי בכלום. שלח לי את השורה: $(grep -o 'assets/index-[^"]*' "$SITE/index.html" | tr '\n' ' ')"
[ -s "$SITE/assets/$OLD" ] || die "קובץ האתר הנוכחי חסר — לא נגעתי בכלום"

T=$(mktemp) || die "אין מקום לקובץ זמני"; trap 'rm -f "$T"' EXIT
echo "① מוריד"
curl -fsSL -m 90 "${SRC:-https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:?חסר ZOVEX_REF}/vps-bot/site-v24-desk.js}" -o "$T" || die "ההורדה נכשלה — לא נגעתי בכלום"
[ "$(sha256sum < "$T" | cut -d' ' -f1)" = "$SUM" ] || die "הקובץ ירד פגום — לא נגעתי בכלום"
install -m 644 "$T" "$SITE/assets/$NEW" || die "ההעתקה נכשלה"
echo "② מחליף בדפים"
if swap "$OLD" "$NEW" && echo "③ בודק שהאתר עונה" && live "$NEW"; then
  echo "✅ מותקן. באתר: רענון חזק במחשב עם Ctrl+F5."
  echo "   לחזרה לנגן הקודם: sudo bash $0 --rollback"
else
  swap "$NEW" "$OLD"; die "הבדיקה נכשלה, החזרתי את הקודם. שלח לי את הפלט."
fi
