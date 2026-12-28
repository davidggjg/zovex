#!/bin/bash
# ZOVEX · תצוגה מקדימה עם הפוסטר בשיתוף קישור לסרט/סדרה. --rollback להסרה.
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
DIR=/opt/zovex-bot; PY="$DIR/venv_k/bin/python"; [ -x "$PY" ] || PY="$DIR/venv/bin/python"
RAW="https://raw.githubusercontent.com/davidggjg/zovex/$REF/vps-bot"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
die(){ echo "❌ $*"; exit 1; }
for f in fix_og_render.py nginx_og.py; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "הורדת $f נכשלה"; done
SITE=$(grep -lE "server_name[^;]*zovex\.duckdns\.org" /etc/nginx/sites-enabled/* 2>/dev/null | head -1)
[ -n "$SITE" ] || die "לא נמצא קובץ nginx של האתר"
SITE=$(readlink -f "$SITE"); echo "   קובץ nginx: $SITE"
if [ "${1:-}" = "--rollback" ]; then
  python3 $T/nginx_og.py "$SITE" --revert; nginx -t && systemctl reload nginx
  MAIN_PY=$DIR/main.py python3 $T/fix_og_render.py --revert; systemctl restart zovex-bot; echo "✅ הוסר"; exit 0; fi
cp $DIR/main.py $T/main.before; cp "$SITE" $T/site.before
# ── 1. שרת ───────────────────────────────────────────────────────────────
MAIN_PY=$DIR/main.py python3 $T/fix_og_render.py || die "התיקון לשרת לא הוחל (לא שונה כלום)"
"$PY" -m py_compile $DIR/main.py || { cp $T/main.before $DIR/main.py; die "שגיאת תחביר — שוחזר"; }
systemctl restart zovex-bot
ok=0; for i in $(seq 1 45); do sleep 2; curl -fsS -m 5 -o /dev/null http://127.0.0.1:8000/app/version && { ok=1; break; }; done
[ $ok = 1 ] || { cp $T/main.before $DIR/main.py; systemctl restart zovex-bot; die "השרת לא עלה — שוחזר"; }
# ── 2. nginx: בדיקת תקינות לפני טעינה, שחזור אוטומטי בכשל ─────────────────
python3 $T/nginx_og.py "$SITE" || die "עדכון nginx נכשל (לא שונה כלום)"
if ! nginx -t 2>$T/ngx.err; then cat $T/ngx.err; cp $T/site.before "$SITE"; rm -f /etc/nginx/conf.d/zovex-og.conf; die "nginx -t נכשל — שוחזר"; fi
nginx -T 2>/dev/null | grep -q zv_og_ua || { cp $T/site.before "$SITE"; rm -f /etc/nginx/conf.d/zovex-og.conf; die "conf.d לא נטען ב-nginx — שוחזר"; }
systemctl reload nginx
sleep 1
# ── 3. אימות אמיתי ───────────────────────────────────────────────────────
H="https://zovex.duckdns.org"
SLUG=$(curl -s -m 60 http://127.0.0.1:8000/content/lite | python3 -c "import json,sys;d=[m for m in json.load(sys.stdin) if m.get('custom_slug') and m.get('thumbnail_url') and not m.get('series_name')];print(d[0]['custom_slug'] if d else '')")
if [ -n "$SLUG" ]; then
  echo "   בדיקה עם /$SLUG/watch:"
  echo "   WhatsApp → $(curl -s -m 20 -A 'WhatsApp/2.24' "$H/$SLUG/watch" | grep -oE 'og:(title|image)" content="[^"]{0,70}' | sed 's/" content="/: /' | tr '\n' ' ')"
  echo "   משתמש רגיל → $(curl -s -m 20 -A 'Mozilla/5.0 Chrome/120' "$H/$SLUG/watch" | grep -c 'id="root"') (1 = האתר הרגיל)"
  echo "   תמונה לוואטסאפ → $(curl -s -m 20 -o /dev/null -w '%{http_code}' -A 'WhatsApp/2.24' "$H/og.jpg")"
fi
echo "✅ שיתוף קישור לסרט/סדרה מציג עכשיו את הפוסטר והשם (וואטסאפ, טלגרם, פייסבוק ועוד)."
