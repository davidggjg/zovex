#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · פריסת האתר על השרת. zovex.duckdns.org יציג את האתר עצמו, וה-API
# (סטרימינג/תוכן/היסטוריה/פאנל) ימשיך לרוץ על אותו שרת דרך nginx. הרץ כ-root:
#     bash site.sh
# ─────────────────────────────────────────────────────────────────────────────
set -u
DOMAIN="zovex.duckdns.org"
SITE_DIR="/opt/zovex-site"
TGZ_URL="https://raw.githubusercontent.com/davidggjg/zovex/claude/vps-bot-deploy/vps-bot/site.tgz"
echo "════════ ZOVEX · פריסת אתר ════════"

echo "── 1/3 · מוריד ופורס את קבצי האתר ──"
mkdir -p "$SITE_DIR"
if ! curl -fsSL "$TGZ_URL" -o /tmp/zovex-site.tgz; then echo "❌ הורדת site.tgz נכשלה"; exit 1; fi
find "$SITE_DIR" -mindepth 1 -delete 2>/dev/null
tar xzf /tmp/zovex-site.tgz -C "$SITE_DIR"
echo "   נפרס ל-$SITE_DIR"

echo "── 2/3 · מגדיר nginx (אתר ב-/, API לבוט) ──"
cat >/etc/nginx/snippets/zovex-proxy.conf <<'EOF'
proxy_pass http://127.0.0.1:8000;
proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
EOF
cat >/etc/nginx/snippets/zovex-stream.conf <<'EOF'
proxy_pass http://127.0.0.1:8000;
proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_buffering off;
proxy_request_buffering off;
proxy_read_timeout 3600s;
proxy_send_timeout 3600s;
EOF

cat >/etc/nginx/sites-available/zovex <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    return 301 https://\$host\$request_uri;
}
server {
    listen 443 ssl;
    server_name $DOMAIN;
    ssl_certificate     /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;
    client_max_body_size 0;
    root $SITE_DIR;
    index index.html;

    # ── אבטחה: מסתיר גרסת nginx (מונע זיהוי חולשות לפי גרסה) + כותרות אבטחה ──
    server_tokens off;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header Permissions-Policy "geolocation=(), microphone=(), camera=()" always;
    # CSP מרשה (default-src *) כדי לא לשבור פרסומות/וידאו/תמונות/iframes, אבל
    # קיים ומגן מפני clickjacking (frame-ancestors) — מספק את דרישת ה-CSP.
    add_header Content-Security-Policy "default-src * data: blob: 'unsafe-inline' 'unsafe-eval'; frame-ancestors 'self'" always;

    # דחיסה — רק לטקסט/JSON (לא לוידאו!). מקטין את /content פי ~10 → טעינה מהירה.
    gzip on;
    gzip_proxied any;
    gzip_min_length 1024;
    gzip_comp_level 5;
    gzip_types application/json application/javascript text/css text/plain image/svg+xml application/xml;

    # ── API → הבוט (uvicorn 127.0.0.1:8000) ──
    location /stream/      { include snippets/zovex-stream.conf; }
    location /cast/        { include snippets/zovex-stream.conf; }
    location /hls-relay/   { include snippets/zovex-stream.conf; }
    location /speedtest    { include snippets/zovex-stream.conf; }
    location /content      { include snippets/zovex-proxy.conf; }
    location = /movies.json { include snippets/zovex-proxy.conf; }
    location /api/         { include snippets/zovex-proxy.conf; }
    location /admin        { include snippets/zovex-proxy.conf; }
    location /panel        { include snippets/zovex-proxy.conf; }
    location /uploads/     { include snippets/zovex-proxy.conf; }
    location /feedback/    { include snippets/zovex-proxy.conf; }
    location /reviews/     { include snippets/zovex-proxy.conf; }
    location /app/         { include snippets/zovex-proxy.conf; }
    location ~ ^/zovex-[0-9][0-9.]*\.apk$ { include snippets/zovex-proxy.conf; }
    location /pool/        { include snippets/zovex-proxy.conf; }
    location /import/      { include snippets/zovex-proxy.conf; }
    location /channels/    { include snippets/zovex-proxy.conf; }
    location = /ping       { include snippets/zovex-proxy.conf; }
    location = /restart    { include snippets/zovex-proxy.conf; }
    location = /dashboard  { include snippets/zovex-proxy.conf; }

    # ── חוסם probing של קבצים רגישים: מחזיר 404 במקום דף הבית (SPA fallback) ──
    # בלי זה סורקים חושבים ש-/.env /.git /wp-config.php וכו' "חשופים" (הם לא —
    # הם סתם מקבלים את index.html). מחזירים 404 → הסורק מבין שאין שם כלום.
    location ~ /\.(?!well-known) { return 404; }               # .env .git .htaccess ...
    location ~* \.(php|sql|env|ini|conf|cfg|bak|old|log|sqlite|db)$ { return 404; }

    # ── ZOVEX-EPG-DIR · לוח נפרד לכל ערוץ ──
    # דף ערוץ צריך ~19KB; בלי זה הוא מוריד את הקובץ המלא, 1.77MB.
    location /epg/ {
        alias /opt/zovex-bot/data/epg/;
        add_header Cache-Control "public, max-age=300" always;
        default_type application/json;
    }

    # ── ZOVEX-EPG-ALIAS · לוח השידורים יושב מחוץ לתיקיית האתר ──
    # השורה find … -delete למעלה מוחקת את כל $SITE_DIR בכל פריסה. כשהלוח ישב
    # שם הוא נמחק בכל פריסה, ו-try_files החזיר את index.html בתשובה ל-
    # /epg.json — כלומר "200 תקין" עם HTML במקום נתונים, וכל הלוחות ריקים.
    # epg_build.py כותב ל-/opt/zovex-bot/data, וזה מגיש אותו משם.
    location = /epg.json {
        alias /opt/zovex-bot/data/epg.json;
        add_header Cache-Control "no-cache" always;
        default_type application/json;
    }

    # ── נכסים ישנים עם קידומת /zovex/ (למשל לוגו של שידור חי) ──
    location /zovex/ { alias $SITE_DIR/; }

    # ── האתר (SPA) — כל השאר ──
    location / { try_files \$uri \$uri/ /index.html; }
}
EOF
ln -sf /etc/nginx/sites-available/zovex /etc/nginx/sites-enabled/zovex
rm -f /etc/nginx/sites-enabled/default
if nginx -t; then systemctl reload nginx; else echo "❌ שגיאת nginx config"; exit 1; fi

echo "── 3/3 · סיום ──"
echo "════════ ✅ האתר פרוס ════════"
echo "פתח בדפדפן:  https://$DOMAIN     ← האתר עצמו"
echo "דשבורד הבוט:  https://$DOMAIN/dashboard"
echo "פאנל ניהול:   https://$DOMAIN/admin"
