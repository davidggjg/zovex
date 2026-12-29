#!/usr/bin/env bash
# עולם הדרמות · העיצוב החדש בכתובת הרגילה. build_site.py ממשיך לעבוד כרגיל ובונה גם אותו, אז סדרה חדשה עולה לבד.
#   sudo ZOVEX_REF=<SHA> bash deploy_drama_live.sh             # העברה (או עדכון עיצוב)
#   sudo ZOVEX_REF=<SHA> bash deploy_drama_live.sh --rollback  # האתר הישן חוזר בדיוק כמו שהיה
#   sudo ZOVEX_REF=<SHA> bash deploy_drama_live.sh --bot       # רק בדיקה של הבוט
set -u
RAW="https://raw.githubusercontent.com/davidggjg/zovex/${ZOVEX_REF:-claude/telegram-bots-video-freezing-m8rk0n}/vps-bot"
BASE=${DRAMA_DIR:-/var/www/drama}; SITE=$BASE/site; LIB=$BASE/design; BS=$BASE/build_site.py
die(){ echo "❌ $*" >&2; exit 1; }
[ -f "$SITE/index.html" ] && [ -f "$BS" ] || die "לא נמצא $BASE — זה לא השרת של אתר הדרמות"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
get(){ for f in "$@"; do curl -fsSL "$RAW/$f" -o "$T/$f" || die "ההורדה של $f נכשלה — לא נגעתי בכלום"; done; }

if [ "${1:-}" = "--rollback" ]; then
  [ -f "$SITE/old.html" ] || die "האתר הישן כבר פעיל"
  get patch_drama_build.py; python3 "$T/patch_drama_build.py" "$BS" --revert || die "build_site.py לא הוחזר — לא נגעתי באתר"
  mv "$SITE/old.html" "$SITE/index.html"; rm -rf "$SITE/posters" "$SITE/ver.txt" "$LIB"
  echo "↩️ האתר הישן חזר"; exit 0
fi

if [ "${1:-}" != "--bot" ]; then
  get build_drama_new.py drama_art.py drama_new.html patch_drama_build.py check_drama_bot.py
  PY=""
  for p in python3 /opt/zovex-bot/venv_k/bin/python /opt/zovex-bot/venv/bin/python; do "$p" -c 'from PIL import Image, features; assert features.check("webp")' 2>/dev/null && { PY=$(command -v "$p"); break; }; done
  if [ -z "$PY" ]; then echo "מתקין ספריית תמונות…"; apt-get install -y -qq python3-pil >/dev/null 2>&1; python3 -c 'import PIL' 2>/dev/null && PY=$(command -v python3) || die "חסרה ספריית תמונות: apt-get install python3-pil"; fi
  B=$BASE/backup-design-$(date +%Y%m%d-%H%M%S); mkdir -p "$B" && cp -p "$SITE/index.html" "$BS" "$B/" || die "הגיבוי נכשל — לא נגעתי בכלום"
  FIRST=0; [ -f "$SITE/old.html" ] || FIRST=1
  back(){ cp -p "$B/index.html" "$SITE/index.html"; cp -p "$B/build_site.py" "$BS"; [ "$FIRST" = 1 ] && rm -rf "$SITE/old.html" "$SITE/ver.txt" "$SITE/posters" "$LIB"; die "$1 — החזרתי הכול כמו שהיה"; }
  # build_site.py הרגיל רץ על הנתונים שלו, אבל כותב ל-old.html, ומשם נבנה העיצוב החדש
  mkdir -p "$LIB" && cp "$T"/build_drama_new.py "$T"/drama_art.py "$T"/drama_new.html "$LIB/"
  python3 "$T/patch_drama_build.py" "$BS" --py="$PY" || back "build_site.py שונה מהצפוי"
  if [ "$FIRST" = 1 ]; then cp -p "$SITE/index.html" "$SITE/old.html"; fi
  # לפי החבר: מנקשה משודרת שני עד שישי. משתנה רק אם עדיין כתוב הערך הישן
  sed -i 's/"מנקשה":"משודרת עכשיו"/"מנקשה":"שני עד שישי"/' "$BS" "$SITE/old.html" || back "עדכון ימי השידור נכשל"
  "$PY" "$LIB/build_drama_new.py" "$BASE" --live || back "הבנייה נכשלה"
  rm -rf "$LIB/__pycache__"; chmod -R a+rX "$SITE/posters" "$SITE/index.html" "$SITE/ver.txt" "$SITE/old.html"
  grep -q 'id="flag"' "$SITE/index.html" || back "הדף החדש לא תקין"
  echo "✅ העיצוב החדש בכתובת הרגילה. גיבוי: $B"
else get check_drama_bot.py; fi
echo; python3 "$T/check_drama_bot.py" "$BASE"
