#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · nginx אינו מעביר את /fs לשרת — האפליקציה מקבלת דף HTML במקום סרט.
#
# נמדד ע"י סשן האנדרואיד (12/2026), אותו פריט, חתימה תקפה:
#     /fs/…      200  text/html   3947B     ✘ דף הבית (SPA fallback)
#     /stream/…  200  video/mp4   2.55GB    ✔
#     /vh/…      200  m3u8                  ✔
# ‎/vodinfo‎ מחזיר url=/fs לכל MP4 שה-moov שלו בסוף, ו-ExoPlayer זורק
# ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED. המסלול קיים ב-main.py
# (vodfix_faststart, תומך ב-Range) — חסר רק הניתוב, כמו ‎/vodinfo‎ לפני
# fix_nginx_vodinfo.sh. מנותב כמו ‎/stream‎ (snippets/zovex-stream.conf).
#
# reload של nginx הדרגתי ואינו מנתק צופים.
#   sudo bash fix_nginx_fs.sh            sudo bash fix_nginx_fs.sh --remove
# ─────────────────────────────────────────────────────────────────────────────
# בלי pipefail באיתור: ‎grep | head‎ מחזיר את כישלון ה-grep, ו-set -e
# הפיל את הסקריפט **בלי להדפיס מילה**. זה בדיוק מה שקרה בהרצה
# הראשונה אצל דוד: "❌ תיקון nginx נכשל" בלי שום סיבה.
set -u
PORT="${API_PORT:-8000}"
MARK="# zovex-fs"

# איתור הקובץ לפי שלושה סימנים, לא אחד: ההנחה שהעוגן הוא
# "root /opt/zovex-site;" במדויק אינה נכונה בכל התקנה — רווחים,
# נתיב אחר, או server block מפוצל.
DIRS="/etc/nginx/sites-enabled /etc/nginx/conf.d /etc/nginx/sites-available"
find_conf() {
  for pat in 'root[[:space:]]\+/opt/zovex-site' 'proxy_pass[^;]*127\.0\.0\.1:8000' 'server_name[^;]*zovex'; do
    # ‎-R‎ ולא ‎-r‎: sites-enabled הוא כמעט תמיד קישורים סימבוליים
    # ל-sites-available, ו-grep -r מדלג עליהם בשקט. זו הסיבה שהריצה
    # הראשונה נכשלה בלי להדפיס מילה.
    f=$(grep -RlE -- "$pat" $DIRS 2>/dev/null | grep -v '\.bak' | head -1)
    [ -n "$f" ] && { echo "$f"; return 0; }
  done
  return 1
}
CONF=$(find_conf) || true
if [ -z "${CONF:-}" ]; then
  echo "❌ לא מצאתי את קובץ ה-nginx של האתר. מה שקיים:"
  ls -1 $DIRS 2>/dev/null | sed 's/^/     /'
  echo "   חפש ידנית:  grep -rl zovex /etc/nginx/"
  exit 1
fi
# הקישור מוביל לקובץ האמיתי; עורכים אותו ולא את הקישור, כדי שהגיבוי
# יהיה של התוכן ולא של הקישור.
CONF=$(readlink -f "$CONF")
echo "קובץ: $CONF"

# נקודת ההכנסה: אחרי שורת ה-root אם יש, אחרת אחרי פתיחת ה-server
# שמאזין ל-443, אחרת אחרי כל server block ראשון.
ANCHOR=$(grep -oE 'root[[:space:]]+/opt/zovex-site[^;]*;' "$CONF" | head -1)
if [ -z "$ANCHOR" ] || [ "$(grep -cF -- "$ANCHOR" "$CONF")" != "1" ]; then
  # נפילה אחורה: שורת server_name, שהיא ייחודית ובתוך ה-server block.
  ANCHOR=$(grep -oE 'server_name[^;]*;' "$CONF" | head -1)
fi
[ -n "$ANCHOR" ] || { echo "❌ לא מצאתי נקודת הכנסה בטוחה ב-$CONF"; echo "   שלח לי:  grep -nE 'root|location' $CONF"; exit 1; }
echo "נקודת הכנסה: $ANCHOR"

if [ "${1:-}" = "--remove" ]; then
  grep -q -- "$MARK" "$CONF" || { echo "לא מותקן."; exit 0; }
  cp -a "$CONF" "$CONF.bak_fs_rm"
  python3 - "$CONF" "$MARK" <<'PY'
import re, sys
path, mark = sys.argv[1], sys.argv[2]
s = open(path, encoding="utf-8").read()
s, n = re.subn(r"\n+[ \t]*" + re.escape(mark) + r" begin\b.*?"
               + re.escape(mark) + r" end[ \t]*(?=\n)", "", s, flags=re.S)
if n == 0:
    sys.exit("✗ לא נמצא הבלוק להסרה")
open(path, "w", encoding="utf-8").write(s)
PY
  if [ "${NGX_DRY:-0}" = "1" ]; then echo "✓ (NGX_DRY) הוסר"; exit 0; fi
  nginx -t && systemctl reload nginx && echo "✓ הוסר"
  exit 0
fi

grep -q -- "$MARK" "$CONF" && { echo "✓ כבר מותקן."; exit 0; }

cp -a "$CONF" "$CONF.bak_fs"
echo "גיבוי: $CONF.bak_fs"

BLOCK=$(printf '%s\n' \
"" \
"    $MARK begin" \
"    # /fs = אותו סרט עם ה-moov בהתחלה. בלי זה נופל לדף הבית (HTML)." \
"    location /fs/ { include snippets/zovex-stream.conf; }" \
"    $MARK end")

python3 - "$CONF" "$ANCHOR" "$BLOCK" <<'PY'
import sys
path, anchor, block = sys.argv[1], sys.argv[2], sys.argv[3]
s = open(path, encoding="utf-8").read()
if s.count(anchor) != 1:
    sys.exit("✗ העוגן מופיע %d פעמים — לא נוגעים בקובץ" % s.count(anchor))
open(path, "w", encoding="utf-8").write(s.replace(anchor, anchor + "\n" + block, 1))
PY

# NGX_DRY=1 מדלג על nginx -t ועל ה-reload, לבדיקת הלוגיקה בלבד.
if [ "${NGX_DRY:-0}" = "1" ]; then
  echo "✓ (NGX_DRY) הבלוק הוכנס, בלי nginx -t ובלי reload"
  exit 0
fi
if ! nginx -t; then
  cp -a "$CONF.bak_fs" "$CONF"
  echo "✗ בדיקת nginx נכשלה — הקובץ שוחזר"
  exit 1
fi
systemctl reload nginx
echo "✓ /fs מנותב. בדיקה (צריך application/json ולא text/html):"
curl -s -o /dev/null -m 15 -w '   %{http_code} %{content_type}\n' "https://zovex.duckdns.org/fs/1/1"
