#!/usr/bin/env bash
# ZOVEX · עמוד ההורדה החדש, ואפליקציית המחשב מוגשת מהשרת ומתעדכנת לבד.
# לא נוגע בשרת הצפייה ולא מפעיל אותו מחדש. nginx נטען בשקט, בלי לנתק צופים.
#   sudo ZOVEX_REF=<SHA> bash deploy_app_page.sh              # התקנה או עדכון
#   sudo ZOVEX_REF=<SHA> bash deploy_app_page.sh --rollback   # העמוד הקודם חוזר
set -u
REF="${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}"
RAW="${ZV_RAW:-https://raw.githubusercontent.com/davidggjg/zovex/$REF}"
SITE=${ZV_SITE:-/opt/zovex-site}; PC=${ZV_PC:-/opt/zovex-bot/data/pc}; LIB=${ZV_LIB:-/opt/zovex-pc}
UNITS=${ZV_UNITS:-/etc/systemd/system}; NGX=${ZV_NGX:-/etc/nginx}; WEB=${ZV_WEB:-https://zovex.duckdns.org}
die(){ echo "❌ $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "צריך sudo"
[ -f "$SITE/app/index.html" ] || die "לא נמצא $SITE/app — זה לא שרת ההזרמה"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
get(){ curl -fsSL "$RAW/$1" -o "$T/$(basename "$1")" || die "ההורדה של $1 נכשלה — לא נגעתי בכלום"; }
CONF=$(grep -RlE '^[[:space:]]*root[[:space:]]+/opt/zovex-site/?[[:space:]]*;' "$NGX/sites-enabled" "$NGX/conf.d" 2>/dev/null | grep -v '\.bak' | head -1)
[ -n "$CONF" ] || die "לא מצאתי את קובץ ה-nginx של האתר"
CONF=$(readlink -f "$CONF")
ngx(){   # משנה, בודק, ובתקלה מחזיר
  cp -a "$CONF" "$T/conf.bak"
  python3 "$T/nginx_pc.py" "$CONF" "$PC" "$@" && nginx -t 2>"$T/ngx.err" && systemctl reload nginx && return 0
  cat "$T/ngx.err" 2>/dev/null; cp -a "$T/conf.bak" "$CONF"; return 1
}
get vps-bot/nginx_pc.py

if [ "${1:-}" = "--rollback" ]; then
  [ -f "$LIB/index.before.html" ] || die "אין עמוד קודם לשחזר"
  cp "$LIB/index.before.html" "$SITE/app/index.html"
  [ -f "$LIB/og-app.before.jpg" ] && cp "$LIB/og-app.before.jpg" "$SITE/og-app.jpg"
  systemctl disable --now zovex-pc.timer 2>/dev/null; rm -f "$UNITS"/zovex-pc.{service,timer}; systemctl daemon-reload
  ngx --revert || die "nginx נשאר עם הכתובת של אפליקציית המחשב"
  rm -rf "$SITE/app-media" "$LIB"
  echo "↩️ העמוד הקודם חזר. קובץ ההתקנה נשאר ב-$PC ואפשר למחוק אותו"; exit 0
fi

echo "① מוריד את העמוד"
get vps-bot/zv_pc_app.py; get public/app/index.html; get public/og-app.jpg
mkdir "$T/media"
for f in $(grep -oE '/app-media/[a-z0-9-]+\.webp' "$T/index.html" | sort -u); do
  curl -fsSL "$RAW/public$f" -o "$T/media/$(basename "$f")" || die "התמונה $f לא ירדה — לא נגעתי בכלום"
done
grep -q 'id="faq"' "$T/index.html" || die "העמוד לא תקין — לא נגעתי בכלום"

echo "② אפליקציית המחשב"
mkdir -p "$LIB"; cp "$T/zv_pc_app.py" "$LIB/"
python3 "$LIB/zv_pc_app.py" "$PC"
[ -s "$PC/ZOVEX-Setup.exe" ] && [ -s "$PC/pc.json" ] || die "קובץ ההתקנה לא הגיע לשרת, ולכן העמוד לא הוחלף"
cat > "$UNITS/zovex-pc.service" <<U
[Unit]
Description=ZOVEX desktop installer updater
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $LIB/zv_pc_app.py $PC
Nice=15
IOSchedulingClass=idle
ProtectSystem=strict
ReadWritePaths=$PC
PrivateTmp=true
NoNewPrivileges=true
U
cat > "$UNITS/zovex-pc.timer" <<U
[Unit]
Description=Check for a new ZOVEX desktop installer
[Timer]
OnCalendar=*:07,37
RandomizedDelaySec=120
Persistent=true
[Install]
WantedBy=timers.target
U
systemctl daemon-reload && systemctl enable -q --now zovex-pc.timer || die "הבדיקה האוטומטית לא הופעלה, ולכן העמוד לא הוחלף"

echo "③ nginx"
ngx || die "nginx לא עודכן והקובץ שלו הוחזר. העמוד לא הוחלף"
sleep 1
WANT=$(stat -c %s "$PC/ZOVEX-Setup.exe")
GOT=$(curl -fsSI -m 20 "$WEB/ZOVEX-Setup.exe" | tr -d '\r' | awk 'tolower($1)=="content-length:"{print $2}')
if [ "$GOT" != "$WANT" ]; then ngx --revert; die "הקובץ לא מוגש כמו שצריך (קיבלתי '$GOT' במקום $WANT). nginx הוחזר והעמוד לא הוחלף"; fi

echo "④ העמוד"
[ -f "$LIB/index.before.html" ] || { cp -p "$SITE/app/index.html" "$LIB/index.before.html"; cp -p "$SITE/og-app.jpg" "$LIB/og-app.before.jpg" 2>/dev/null; }
mkdir -p "$SITE/app-media" && cp "$T"/media/* "$SITE/app-media/" && chmod -R a+rX "$SITE/app-media"
install -m 644 "$T/og-app.jpg" "$SITE/og-app.jpg"
install -m 644 "$T/index.html" "$SITE/app/index.new" && mv "$SITE/app/index.new" "$SITE/app/index.html"
curl -fsS -m 20 "$WEB/app/" | grep -q 'id="faq"' || die "העמוד הועתק אבל לא מוגש. להחזרה: --rollback"
echo
echo "✅ מוכן: $WEB/app/"
echo "   המחשב: $WEB/ZOVEX-Setup.exe · גרסה חדשה שתפורסם תעלה לכאן לבד תוך חצי שעה"
