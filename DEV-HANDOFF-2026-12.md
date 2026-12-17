# ZOVEX · מסמך העברה למפתח (דצמבר 2026)

> משלים את `OPERATIONS.md` (מדריך התפעול המלא) ואת `HANDOFF.md`. כאן: המצב העדכני, איפה כל דבר, ואיך מעדכנים ובודקים.
> **אין כאן סודות.** טוקנים, סיסמאות ו-`sign_secret` נמצאים רק בשרת.

---

## 1 · מאגרים וענפים

| מה | מאגר | ענף |
|---|---|---|
| שרת (`main.py`), פאנל (`admin.html`), סקריפטי התקנה | `davidggjg/zovex` → תיקייה `vps-bot/` | `claude/telegram-bots-video-freezing-m8rk0n` (העבודה העדכנית) |
| האתר (React/Vite) — קוד מקור | `davidggjg/zovex` → `src/`, `public/`, `index.html` | אותו ענף. האתר הבנוי נארז ל-`vps-bot/site-vNN.tgz` (האחרון: `site-v18.tgz`) |
| אפליקציית אנדרואיד (React Native, נגן Shaka/hls.js בתוך WebView) | `davidggjg/zovex-android` | הענף שממנו נבנה ה-APK — **לברר מול בעל המאגר**; הבנייה ב-GitHub Actions |
| ענף ברירת מחדל | `main` | לא בשימוש לפריסה |

- `update_all.sh` עדיין מצביע על ענף ישן (`claude/hls-relay-schema-port-ll8xiz`). הפריסות האחרונות נעשו בסקריפטים בודדים שמקבלים `ZOVEX_REF`.
- המאגר `davidggjg/zovex` **ציבורי**. לא לשמור בו סודות. `vps-bot/zv_tokens_cfg.json` מוחרג ב-gitignore.

---

## 2 · מה רץ בשרת

```
nginx :443 ─┬─ /         → קבצים סטטיים מ-/opt/zovex-site (האתר)
            ├─ /epg/     → /opt/zovex-bot/data/epg
            └─ כל השאר   → 127.0.0.1:8000 (zovex-bot)

zovex-bot.service → /opt/zovex-bot/main.py (FastAPI/uvicorn, פורט 8000)
                    פייתון: /opt/zovex-bot/venv_k (kurigram 2.2.27) — drop-in של systemd: zz-kurigram.conf
                    (venv/ הישן עם Pyrogram 2.0.106 נשאר לחזרה)
```

`zovex-bot` אחראי על הכל: הזרמת VOD מטלגרם, ממסר הערוצים החיים (`/hls-relay`), ה-API, הפאנל (`/admin`), בוט ההעלאה, ייבוא ממאגרים, היסטוריה ומשוב.

### תיקיות חשובות

```
/opt/zovex-bot/
├── main.py              ← השירות כולו
├── admin.html           ← הפאנל (מוגש ב-/admin)
├── .env                 ← הגדרות (API_ID, API_HASH, BOT_TOKEN, STREAM_CHANNEL_ID ...)
├── stream_bots.txt      ← טוקני בוטי ההזרמה (pool)
├── venv_k/  venv/       ← סביבות פייתון (kurigram / pyrogram)
├── main.py.bak_*        ← גיבוי אוטומטי לכל תיקון שהוחל
└── data/
    ├── content.json     ← הקטלוג (מקור האמת)
    ├── content_backups/ ← גיבויים אוטומטיים
    ├── edge_cache/      ← ראש+זנב של קבצים (דיסק)
    ├── name_prefixes.json, import_seen_cache.json ← זיהוי/ייבוא
    ├── tgq_probe.json   ← תוצאת בדיקת האיכויות של טלגרם
    └── *.session        ← סשנים של טלגרם
/opt/zovex-site/         ← האתר הבנוי
/tmp/zovex-vt/           ← מקטעי ההמרה של /vt (זמני)
```

---

## 3 · מסלולי הזרמה (חשוב לכל עבודה על הנגנים)

| מסלול | מה עושה | מתי |
|---|---|---|
| `/stream/{chat}/{msg}?exp=&sig=` | MP4 ישיר עם Range, מטלגרם דרך pool בוטים | ברירת מחדל לקבצים שהדפדפן מנגן |
| `/vodinfo/{chat}/{msg}` | מחליט איזה קישור לנגן (ישיר / תיקון / המרה) | הנגן שואל לפני ניגון |
| `/vf/...` (vodfix) | מזיז moov להתחלה ומתקן קבצים | MP4 עם moov בסוף |
| `/vt/{chat}/{msg}/index.m3u8` | ffmpeg → HLS/fMP4 בזמן אמת (`-c:v copy` ל-h264, אחרת libx264) | MKV/AVI/קול לא נתמך |
| `/hls-relay/...` | ממסר לשידורים חיים | ערוצים חיים |

הקישורים חתומים (`exp` + `sig`, HMAC עם `data/sign_secret.txt`) ונבדק `check_hotlink`.

### שכבת ההזרמה מטלגרם
- `pick_stream_bot_for` → `_get_bot_msg_fast` → `_file_location` → `get_media_session_pool_gen` → `_get_block` (בלוקים של 1MB).
- ברירת מחדל: `STREAM_PINNED=1` → `_pinned_stream` (בוט אחד לבקשה, 4MB קדימה).
- **חדש — `ra_stream` (מותקן ופעיל):** 3 בוטים במקביל, 24MB מראש ב-RAM, hedge אחרי 2.5 שניות. הגדרות ב-env: `STREAM_RA`, `STREAM_RA_LANES`, `STREAM_RA_AHEAD_MB`, `STREAM_RA_HEDGE`. מונים: `curl -s http://127.0.0.1:8000/ra/stats`.

---

## 4 · איך מעדכנים את השרת (השיטה הקבועה)

כל שינוי = **פאץ' פייתון אידמפוטנטי** (`vps-bot/fix_*.py`) + **סקריפט התקנה** (`vps-bot/deploy_*.sh`):
- הפאץ' תומך ב-`--check` (בדיקה יבשה) וב-`--revert`, ושומר גיבוי `main.py.bak_<שם>`.
- סקריפט ההתקנה מוריד את הפאץ' מגיטהאב לפי SHA קבוע, מחיל, **שואל אם להפעיל מחדש עכשיו**, ואם `/ping` לא עונה אחרי ההפעלה — מחזיר לגיבוי לבד.
- הפעלה מחדש של `zovex-bot` מחברת מחדש את כל הבוטים (כמה דקות). עדיף לבחור זמן שקט.

תבנית הפקודה:
```
curl -fsSL "https://raw.githubusercontent.com/davidggjg/zovex/<SHA>/vps-bot/deploy_X.sh" -o /tmp/x.sh && sudo ZOVEX_REF=<SHA> bash /tmp/x.sh
# חזרה:
sudo ZOVEX_REF=<SHA> bash /tmp/x.sh --rollback
```

אתר: `deploy_site_vNN.sh` מחליף את `/opt/zovex-site` עם גיבוי `/opt/zovex-site.bak_vNN_*` ותומך ב-`--rollback`.

### תיקונים שהותקנו לאחרונה
| תיקון | קומיט | מה |
|---|---|---|
| `deploy_ra_stream.sh` | `68b9815` | הזרמה מכמה בוטים במקביל |
| `deploy_mf_synopsis.sh` | `f1acd3d` | זיהוי שמות (כיתוב → שם קובץ → תקציר דרך DuckDuckGo) בייבוא ובבוט ההעלאה |
| `deploy_import_names.sh` | `8b4dd06` | זיהוי שמות בסגנון METFLIX + ייבוא מהיר ב-ForwardMessages |
| `deploy_tgq_probe.sh` | `e731741` | בדיקה בלבד: alt_documents / CDN (תוצאה: אין לערוץ שלנו) |

---

## 5 · פקודות בדיקה (קריאה בלבד)

```
systemctl status zovex-bot --no-pager | head -5            # השירות רץ?
curl -s http://127.0.0.1:8000/ping                         # עונה?
curl -s http://127.0.0.1:8000/ra/stats                     # מוני ההזרמה המקבילה
journalctl -u zovex-bot --since "30 min ago" --no-pager | grep -E "pinned|ra:|vt:|vodfix|FloodWait" | tail -40
journalctl -u zovex-bot -n 80 --no-pager                   # שגיאות אחרונות
tail -n 50 /var/log/nginx/access.log | grep -E "/stream/|/vt/|/vf/"   # מה הנגנים מבקשים
pgrep -af ffmpeg | cut -c1-150                             # המרות /vt פעילות
ls /tmp/zovex-vt/                                          # תיקיות המרה
df -h / ; du -sh /opt/zovex-bot/data/edge_cache            # דיסק
free -h                                                     # זיכרון (ra_stream ≈ 24MB לצופה)
```

---

## 6 · בעיות פתוחות

1. **`/vt` מתחיל מחדש כל ~75 שניות** בפריט `-1003936100530/21088` (mpeg4, קידוד מלא). ffmpeg מת וההמרה מתחילה מאפס, והצופה נתקע. הפלט של ffmpeg הולך ל-DEVNULL, ולכן הסיבה לא ידועה. צעד ראשון: להריץ את אותה פקודת ffmpeg ידנית עם `-loglevel warning`, ולבדוק את `VODFIX_SRC_PORT` (אם מוגדר, `/vt` קורא משרת Go בפורט 8099 ולא דרך `ra_stream`).
2. **`ra_stream`: בלוק שלא הגיע 40 שניות** בזמן ניתוק של DC4 (`STREAM_RA` → `RA_BLOCK_MAX_WAIT=40`). לשקול 12–15 שניות.
3. **"Could not get future salts" כל דקה**: סשן אחד שלא עונה. לזהות לאיזה בוט הוא שייך ולהוציא אותו.
4. **שידור חי שעובד באתר ולא באפליקציה** (`/hls-relay/082dd340.amazzin.pw/...`): לא נחקר עד הסוף.
5. `update_all.sh` מצביע על ענף ישן.
