#!/bin/bash
# ZOVEX · ראוטר ביקורות לאפליקציה. שימוש: bash deploy_reviews.sh <אימייל-מנהל>   ·   --rollback להסרה.
# לא נוגע ב-/feedback. ניהול ביקורות דורש גם את סיסמת הפאנל (x-panel-password).
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in reviews_router.py fix_reviews.py nginx_reviews.py; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
if [ "${1:-}" = "--rollback" ]; then
  MAIN_PY=$DIR/main.py python3 $T/fix_reviews.py --revert
  SITE=$(grep -lE "server_name[^;]*zovex\.duckdns\.org" /etc/nginx/sites-enabled/* 2>/dev/null | head -1)
  [ -n "$SITE" ] && python3 $T/nginx_reviews.py "$SITE" --revert && nginx -t && systemctl reload nginx
  systemctl restart zovex-bot; echo "✅ הוסר (הביקורות נשמרו ב-reviews.db)"; exit 0; fi
"$PY" -m py_compile "$T/reviews_router.py" || die "קובץ פגום"
ADMIN="${1:-}"
if ! grep -q '^ZV_ADMIN_EMAILS=.\+' $DIR/.env 2>/dev/null; then
  [ -n "$ADMIN" ] || die "חסר אימייל מנהל. הרץ: bash deploy_reviews.sh <האימייל-שלך>"
  printf '\nZV_ADMIN_EMAILS=%s\n' "$ADMIN" >> $DIR/.env
  echo "   נוסף ZV_ADMIN_EMAILS ל-.env"
fi
cp $DIR/main.py $T/main.before
[ -f $DIR/reviews_router.py ] && cp $DIR/reviews_router.py $T/router.before
cp $T/reviews_router.py $DIR/reviews_router.py
chown --reference=$DIR/main.py $DIR/reviews_router.py 2>/dev/null
MAIN_PY=$DIR/main.py python3 $T/fix_reviews.py || die "התיקון נכשל"
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; die "שגיאת תחביר — שוחזר"; }
systemctl restart zovex-bot
ok=0; for i in $(seq 1 45); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
if [ $ok != 1 ]; then
  cp $T/main.before $DIR/main.py; [ -f $T/router.before ] && cp $T/router.before $DIR/reviews_router.py
  systemctl restart zovex-bot; die "השרת לא עלה — שוחזר"; fi
B=$(curl -s -o $T/b.txt -w '%{http_code}' -m 8 http://127.0.0.1:8000/reviews/list)
echo "   השרת עצמו: /reviews/list → $B"
if [ "$B" = 404 ]; then journalctl -u zovex-bot -n 60 --no-pager | grep -i "review"; die "הראוטר לא נרשם בשרת (ראה שורה למעלה)"; fi
# ── nginx: בלי location /reviews/ הבקשה מקבלת את דף האתר (200 text/html) ──
SITE=$(grep -lE "server_name[^;]*zovex\.duckdns\.org" /etc/nginx/sites-enabled/* 2>/dev/null | head -1)
[ -n "$SITE" ] || die "לא נמצא קובץ nginx של zovex.duckdns.org"
SITE=$(readlink -f "$SITE"); cp "$SITE" $T/site.before
python3 $T/nginx_reviews.py "$SITE" || die "עדכון nginx נכשל"
if ! nginx -t 2>$T/ngx.err; then cat $T/ngx.err; cp $T/site.before "$SITE"; die "nginx -t נכשל — שוחזר"; fi
systemctl reload nginx; sleep 1
# בדיקה דרך nginx, לפי סוג התוכן (לא לפי קוד: נתיב לא מוכר מקבל 200 עם דף האתר)
R=$(curl -s -o $T/r.txt -w '%{http_code} %{content_type}' -m 8 --resolve zovex.duckdns.org:443:127.0.0.1 https://zovex.duckdns.org/reviews/list)
echo "   /reviews/list דרך nginx → $R  $(head -c 100 $T/r.txt)"
case "$R" in
  *application/json*) echo "✅ מערכת הביקורות פעילה ומגיעה לאפליקציה.";;
  *text/html*) die "עדיין מגיע דף האתר — שלח לי: grep -n 'reviews\|feedback' $SITE";;
  *) journalctl -u zovex-bot -n 30 --no-pager | grep -i review; echo "⚠ תשובה לא צפויה";;
esac
