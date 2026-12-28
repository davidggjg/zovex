#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · פריסת האתר v19: כל מה שב-v18, ועוד — ZVX-Guard בצד הלקוח.
# הנגן מפסיק למשוך כתובת חתומה: הוא פותח סשן ניגון (/px/open), מקבל מניפסט
# שתקף רק לסשן הזה, ומפענח כל מקטע (AES-256-CTR) ב-response filter של Shaka.
# מפתח הפענוח נגזר מה-handshake של zv_tokens ואף פעם לא עובר ברשת.
# דורש שבשרת מותקן deploy_zvx_guard.sh. אם הוא לא מותקן, או אם הגארד במצב
# off — /px/open מחזיר 404, הנגן נופל לנתיב הישן והאתר ממשיך לעבוד כרגיל.
# ראו vps-bot/ZVX-GUARD.md.
#
#   sudo bash deploy_site_v19.sh
#   sudo bash deploy_site_v19.sh --rollback
# ─────────────────────────────────────────────────────────────────────────────
set -u

BRANCH="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
# ?t= מכריח את המטמון של raw.githubusercontent להתחדש: בלעדיו פריסה
# מיד אחרי דחיפה מורידה עד חמש דקות את החבילה הקודמת, בשקט.
TGZ_URL="https://raw.githubusercontent.com/davidggjg/zovex/${BRANCH}/vps-bot/site-v19.tgz?t=$(date +%s)"
SITE_DIR="/opt/zovex-site"
DOMAIN="zovex.duckdns.org"
CATALOG="http://127.0.0.1:8000/content/lite"
WORK="/tmp/zovex-site-v19.$$"
TS=$(date +%Y%m%d-%H%M%S)
BAK="/opt/zovex-site.bak_v19_${TS}"

die() { echo "❌ $*" >&2; exit 1; }

if [ "${1:-}" = "--rollback" ]; then
  LAST=$(ls -1dt /opt/zovex-site.bak_v19_* 2>/dev/null | head -1)
  [ -n "$LAST" ] || die "אין גיבוי לשחזר"
  rm -rf "$SITE_DIR" && cp -a "$LAST" "$SITE_DIR" || die "השחזור נכשל"
  echo "✅ שוחזר מ-$LAST"
  exit 0
fi

[ -d "$SITE_DIR" ] || die "$SITE_DIR לא קיים — זה לא השרת הנכון"

# ── 1. node ─────────────────────────────────────────────────────────────────
PRERENDER=1
[ "${SKIP_PRERENDER:-0}" = "1" ] && PRERENDER=0
if [ "$PRERENDER" = "1" ] && ! command -v node >/dev/null 2>&1; then
  echo "❌ node לא מותקן, ובלעדיו אי אפשר לייצר מחדש את דפי ה-SEO."
  echo "   לא נגעתי בכלום. שתי אפשרויות:"
  echo
  echo "   להתקין node (מומלץ, פעם אחת):"
  echo "     curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt-get install -y nodejs"
  echo
  echo "   או לפרוס בלי דפי ה-SEO, במודע:"
  echo "     SKIP_PRERENDER=1 sudo bash $0"
  exit 1
fi

# ── 2. הורדה ─────────────────────────────────────────────────────────────────
mkdir -p "$WORK" || die "לא נוצרה תיקיית עבודה"
trap 'rm -rf "$WORK"' EXIT
echo "① מוריד את האתר הבנוי"
curl -fsSL -H 'Cache-Control: no-cache' "$TGZ_URL" -o "$WORK/site.tgz" || die "ההורדה נכשלה"
tar xzf "$WORK/site.tgz" -C "$WORK" || die "הפריסה מהארכיון נכשלה"
[ -f "$WORK/dist/index.html" ] || die "הארכיון לא מכיל dist/index.html"

# ── 3. prerender ─────────────────────────────────────────────────────────────
if [ "$PRERENDER" = "1" ]; then
  echo "② מייצר דפי SEO מהקטלוג המקומי"
  curl -fsS -m 120 -o /dev/null "$CATALOG" \
    || die "השרת לא מגיש את $CATALOG — בדוק: systemctl status zovex-bot"
  ( cd "$WORK" && SITE_URL="https://$DOMAIN" CATALOG_URL="$CATALOG" \
      node scripts/prerender-routes.js ) || die "ה-prerender נכשל — לא נגעתי באתר"
  PAGES=$(find "$WORK/dist" -mindepth 2 -name index.html 2>/dev/null | wc -l)
  echo "   נוצרו $PAGES דפים"
  [ "$PAGES" -gt 0 ] || die "לא נוצר אף דף SEO — לא נגעתי באתר"
else
  echo "② מדלג על דפי SEO (SKIP_PRERENDER=1)"
fi

# ── 4. החלפה ─────────────────────────────────────────────────────────────────
echo "③ מגבה ל-$BAK"
cp -a "$SITE_DIR" "$BAK" || die "הגיבוי נכשל"
echo "④ מחליף את קבצי האתר"
rm -rf "${SITE_DIR:?}"/* || { rm -rf "$SITE_DIR"; cp -a "$BAK" "$SITE_DIR"; die "הניקוי נכשל — שוחזר"; }
cp -a "$WORK/dist/." "$SITE_DIR/" || { rm -rf "$SITE_DIR"; cp -a "$BAK" "$SITE_DIR"; die "ההעתקה נכשלה — שוחזר"; }
chown -R www-data:www-data "$SITE_DIR" 2>/dev/null || true

# ── 5. בדיקה ─────────────────────────────────────────────────────────────────
echo "⑤ בודק שהאתר עונה"
CODE=$(curl -ks -o /dev/null -w '%{http_code}' -m 20 "https://$DOMAIN/")
if [ "$CODE" != "200" ]; then
  rm -rf "$SITE_DIR"; cp -a "$BAK" "$SITE_DIR"
  die "האתר החזיר $CODE — שוחזר הגיבוי. שלח לי את הפלט."
fi

# דף הבית מוגש גם כשכל דפי הסרטים שבורים — זה בדיוק מה שקרה כאן קודם,
# ולכן בדיקה שלו בלבד אינה בדיקה. אותן דגימות כמו בתיקון ה-SEO.
echo "   בודק דף סרט עברי"
HOME_TITLE=$(curl -ks -m 20 "https://$DOMAIN/" | grep -o '<title>[^<]*</title>' | head -1)
SEO_OK=0
for N in $(ls "$SITE_DIR" | grep '^[^ -~]' | shuf -n 3); do
  ENC=$(node -e 'process.stdout.write(encodeURIComponent(process.argv[1]))' "$N")
  T=$(curl -ks -m 20 "https://$DOMAIN/$ENC/" | grep -o '<title>[^<]*</title>' | head -1)
  if [ -n "$T" ] && [ "$T" != "$HOME_TITLE" ]; then
    SEO_OK=$((SEO_OK+1)); printf '   ✅ %s\n' "$T"
  else
    printf '   ❌ %s  ->  %s\n' "$N" "${T:-ריק}"
  fi
done
if [ "$SEO_OK" -eq 0 ]; then
  rm -rf "$SITE_DIR"; cp -a "$BAK" "$SITE_DIR"
  chown -R www-data:www-data "$SITE_DIR" 2>/dev/null || true
  die "אף דף סרט לא נענה נכון — שוחזר הגיבוי. שלח לי את הפלט."
fi

echo
echo "✅ נפרס. האתר עונה 200."
echo "   גיבוי: $BAK"
echo "   לשחזור:  sudo bash $0 --rollback"
echo
echo "רענן עם Ctrl+Shift+R, פתח סרט, ואז בדוק שההגנה באמת נכנסה לפעולה:"
echo "  curl -s http://127.0.0.1:8000/guard/stats | python3 -m json.tool"
echo "אמורים לעלות open ו-seg. אם הם נשארים 0 — ראו ZVX-GUARD.md סעיף 8."
