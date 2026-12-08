#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · שחזור הקטלוג מגיבוי אחרי מחיקה בטעות.
#
# save_content() בשרת מעתיק את content.json הקודם ל-
# data/content_backups/content_<זמן>.json לפני כל שמירה. לכן אחרי שמירה
# שמחקה הכל, הגיבוי האחרון שבו יש הרבה פריטים הוא הקטלוג כפי שהיה רגע
# לפני.
#
# מה הסקריפט עושה:
#   1. מציג את הגיבויים האחרונים עם מספר הפריטים בכל אחד.
#   2. בוחר את הגיבוי **החדש ביותר** שיש בו לפחות 50 פריטים ופי 5 מהקטלוג
#      הנוכחי (או את מה שנבחר ב---pick).
#   3. שומר את הקטלוג הנוכחי בצד (content_before_restore_<זמן>.json), כדי
#      שאפשר יהיה לבטל.
#   4. ממזג: הכל מהגיבוי, **ועוד** פריטים מהקטלוג הנוכחי שלא קיימים בגיבוי
#      (מה שהוספת אחרי המחיקה לא הולך לאיבוד).
#   5. כותב באופן אטומי, מעלה את גרסת התוכן (פאנל פתוח עם הרשימה הישנה
#      יקבל 409 ולא ידרוס שוב), ובודק שהשרת מגיש את המספר הנכון.
#
#   sudo bash restore_content.sh              # שחזור אוטומטי
#   sudo bash restore_content.sh --list       # רק להציג גיבויים. לא נוגע בכלום
#   sudo bash restore_content.sh --pick FILE  # לשחזר מגיבוי מסוים
#   sudo bash restore_content.sh --undo       # לבטל את השחזור האחרון
# ─────────────────────────────────────────────────────────────────────────────
set -u
DATA_DIR="${DATA_DIR:-/opt/zovex-bot/data}"
[ -f /opt/zovex-bot/.env ] && D=$(grep -E '^DATA_DIR=' /opt/zovex-bot/.env | tail -1 | cut -d= -f2-) && [ -n "$D" ] && DATA_DIR="$D"
CONTENT="$DATA_DIR/content.json"
BAKDIR="$DATA_DIR/content_backups"
VERFILE="$DATA_DIR/content_version.txt"

die() { echo "❌ $*" >&2; exit 1; }
[ -f "$CONTENT" ] || die "לא נמצא $CONTENT"
[ -d "$BAKDIR" ] || die "לא נמצאה תיקיית גיבויים $BAKDIR"

MODE="auto"; PICK=""
case "${1:-}" in
  --list) MODE="list" ;;
  --pick) MODE="pick"; PICK="${2:-}"; [ -f "$PICK" ] || PICK="$BAKDIR/$PICK"; [ -f "$PICK" ] || die "לא נמצא גיבוי: ${2:-}" ;;
  --undo) MODE="undo" ;;
esac

if [ "$MODE" = "undo" ]; then
  LAST=$(ls -1t "$DATA_DIR"/content_before_restore_*.json 2>/dev/null | head -1)
  [ -n "$LAST" ] || die "אין שחזור לבטל"
  cp -a "$CONTENT" "$DATA_DIR/content_undo_saved_$(date +%s).json"
  python3 - "$LAST" "$CONTENT" "$VERFILE" <<'EOF'
import json, os, sys, tempfile
src, dst, ver = sys.argv[1:4]
data = json.load(open(src, encoding="utf-8"))
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst))
with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
st = os.stat(dst); os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o777)
os.replace(tmp, dst)
try: v = int(open(ver).read().strip())
except Exception: v = 0
open(ver, "w").write(str(v + 1))
print(f"✅ בוטל: הוחזר הקטלוג מלפני השחזור ({len(data)} פריטים)")
EOF
  exit $?
fi

python3 - "$MODE" "$CONTENT" "$BAKDIR" "$VERFILE" "$PICK" <<'EOF'
import json, os, sys, time, glob, tempfile
mode, content, bakdir, verfile, pick = sys.argv[1:6]

def count(p):
    try:
        d = json.load(open(p, encoding="utf-8"))
        return d if isinstance(d, list) else None
    except Exception:
        return None

cur = count(content) or []
baks = sorted(glob.glob(os.path.join(bakdir, "content_*.json")), key=os.path.getmtime, reverse=True)
print(f"📦 הקטלוג עכשיו: {len(cur)} פריטים")
print(f"🗂  גיבויים: {len(baks)} (מהחדש לישן)")
rows = []
for p in baks[:40]:
    d = count(p)
    n = len(d) if d is not None else -1
    rows.append((p, n, d))
    print(f"   {time.strftime('%d/%m %H:%M:%S', time.localtime(os.path.getmtime(p)))}  {n:>6} פריטים  {os.path.basename(p)}")

if mode == "list":
    sys.exit(0)

if mode == "pick":
    chosen = (pick, len(count(pick) or []), count(pick))
else:
    need = max(50, len(cur) * 5)
    chosen = next((r for r in rows if r[1] >= need), None)
    if not chosen:
        # אולי הגיבוי הטוב ישן יותר מ-40 האחרונים
        for p in baks[40:]:
            d = count(p)
            if d and len(d) >= need:
                chosen = (p, len(d), d); break
if not chosen or not chosen[2]:
    print("❌ לא נמצא גיבוי עם מספיק פריטים. לא נגעתי בכלום.")
    print("   הרץ עם --list וכתוב לי מה מופיע.")
    sys.exit(1)

p, n, data = chosen
print(f"\n✔ נבחר: {os.path.basename(p)}  ({n} פריטים, "
      f"{time.strftime('%d/%m %H:%M:%S', time.localtime(os.path.getmtime(p)))})")

# שמירת המצב הנוכחי בצד
side = os.path.join(os.path.dirname(content), f"content_before_restore_{int(time.time())}.json")
with open(side, "w", encoding="utf-8") as f: json.dump(cur, f, ensure_ascii=False, indent=2)
print(f"💾 הקטלוג הנוכחי נשמר בצד: {side}")

# מיזוג: פריטים חדשים מהקטלוג הנוכחי שלא בגיבוי
def key(e):
    return e.get("id") or (e.get("video_url"), e.get("title"), e.get("episode_number"))
have = {key(e) for e in data}
extra = [e for e in cur if key(e) not in have]
merged = data + extra
if extra:
    print(f"➕ נוספו {len(extra)} פריטים שהוספת אחרי המחיקה: " +
          ", ".join(str(e.get('series_name') or e.get('title')) for e in extra[:5]))

fd, tmp = tempfile.mkstemp(dir=os.path.dirname(content))
with os.fdopen(fd, "w", encoding="utf-8") as f: json.dump(merged, f, ensure_ascii=False, indent=2)
st = os.stat(content); os.chown(tmp, st.st_uid, st.st_gid); os.chmod(tmp, st.st_mode & 0o777)
os.replace(tmp, content)
try: v = int(open(verfile).read().strip())
except Exception: v = 0
open(verfile, "w").write(str(v + 1))
print(f"✅ הקטלוג שוחזר: {len(merged)} פריטים (גרסת תוכן {v} → {v+1})")
EOF
RC=$?
[ "$MODE" = "list" ] && exit $RC
[ $RC -eq 0 ] || exit $RC

# ── בדיקה: מה השרת מגיש עכשיו ───────────────────────────────────────────────
sleep 1
N=$(curl -s -m 30 http://127.0.0.1:8000/content/lite | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d) if isinstance(d,list) else len(d.get("items",[])))' 2>/dev/null)
echo "🌐 השרת מגיש עכשיו: ${N:-?} פריטים"
echo
echo "⚠️  חשוב: סגור וטען מחדש כל לשונית של פאנל הניהול שהייתה פתוחה."
echo "   פאנל פתוח עדיין מחזיק את הרשימה הקצרה בזיכרון."
echo "   לביטול השחזור: sudo bash $0 --undo"
