#!/usr/bin/env bash
# ZOVEX · כל רצועות הכתוביות מקובץ וידאו בשרת הטורנטים → קובץ ZIP אחד עם קישור.
#   sudo bash extract_subs.sh "<קישור /files/ או נתיב לקובץ>"
# רצים בשרת שבו יושבים הקבצים (שרת הקידוד). קובץ הווידאו נקרא בלבד ולא משתנה.
set -u
ROOT=${ROOT:-/home/torrents/complete}; BASE=https://zovex.duckdns.org/files
die(){ echo "❌ $*" >&2; exit 1; }
[ $# -eq 1 ] || die 'חסר קישור: sudo bash extract_subs.sh "<קישור>"'
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || die "ffmpeg לא מותקן כאן"
[ -d "$ROOT" ] || die "אין כאן $ROOT — מריצים בשרת הקידוד, שבו יושבים הטורנטים"
IN=$(python3 - "$1" "$ROOT" <<'PY'
import os, sys, urllib.parse as u
a, root = sys.argv[1], os.path.realpath(sys.argv[2])
p = os.path.join(root, u.unquote(u.urlsplit(a).path).split("/files/", 1)[-1]) if "://" in a else a
p = os.path.realpath(p)
if p.startswith(root + "/") and os.path.isfile(p): print(p)
PY
)
[ -n "$IN" ] || die "הקובץ לא נמצא ב-$ROOT"
NAME=$(basename "$IN"); OUT="${IN%.*}.subs.zip"
W=$(mktemp -d /var/tmp/zvsubs.XXXXXX) || die "אין תיקייה זמנית"; trap 'rm -rf "$W" "$OUT.part"' EXIT
mkdir "$W/s"
ffprobe -v error -select_streams s -show_entries stream=index,codec_name:stream_tags=language,title:stream_disposition=forced -of json "$IN" > "$W/p.json" || die "הקובץ לא נקרא"
python3 - "$W" <<'PY' || exit 1
import json, re, sys
w = sys.argv[1]; ext = {"subrip": "srt", "ass": "ass", "ssa": "ass", "webvtt": "vtt", "hdmv_pgs_subtitle": "sup", "mov_text": "srt", "text": "srt"}
args, skip = [], []
for n, s in enumerate(json.load(open(w + "/p.json")).get("streams", []), 1):
    t = s.get("tags", {}); c = s.get("codec_name", "?"); e = ext.get(c)
    name = "_".join(x for x in (f"{n:02d}", t.get("language", "und"), re.sub(r"[^\w-]+", "-", t.get("title", "")).strip("-")[:40],
                                "forced" if s.get("disposition", {}).get("forced") else "") if x)
    if not e: skip.append(f"{name} ({c})"); continue
    args += ["-map", f"0:{s['index']}", "-c:s", "srt" if c in ("mov_text", "text") else "copy", f"{w}/s/{name}.{e}"]
if skip: print("⚠️ סוג לא נתמך, דילגתי:", ", ".join(skip))
if not args: sys.exit("❌ אין בקובץ רצועות כתוביות שאפשר לחלץ")
open(w + "/args", "w").write("\0".join(args) + "\0")
print(f"נמצאו {len(args)//5} רצועות. מחלץ (קורא את כל הקובץ, כמה דקות)…")
PY
mapfile -d '' -t A < "$W/args"
ionice -c3 nice -n 10 ffmpeg -nostdin -v error -stats -y -i "$IN" "${A[@]}" || die "החילוץ נכשל"
echo
python3 - "$W/s" "$OUT.part" <<'PY' || die "יצירת ה-ZIP נכשלה"
import os, sys, zipfile
d, o = sys.argv[1:]; ok = [f for f in sorted(os.listdir(d)) if os.path.getsize(f"{d}/{f}")]
if not ok: sys.exit("כל הרצועות ריקות")
with zipfile.ZipFile(o, "w", zipfile.ZIP_DEFLATED) as z:
    for f in ok: z.write(f"{d}/{f}", f)
print(f"✅ {len(ok)} קובצי כתוביות:", ", ".join(ok))
PY
chmod 644 "$OUT.part"; chown --reference="$IN" "$OUT.part" 2>/dev/null; mv -f "$OUT.part" "$OUT" || die "השמירה נכשלה"
python3 - "$OUT" "$ROOT" "$BASE" <<'PY'
import os, sys, urllib.parse as u
o, r, b = sys.argv[1:]; print("\n🔗 הקישור לקובץ:\n" + b + "/" + u.quote(os.path.relpath(o, os.path.realpath(r))))
PY
