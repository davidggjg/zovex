#!/usr/bin/env bash
# ZOVEX · טורנט שסיים לזרוע נעצר, והקובץ נשאר. קודם: qBittorrent מחק גם את הקובץ.
# קודם מראה מה נמחק ולמה. בלי הפעלה מחדש, והורדות שרצות ממשיכות.   sudo bash qbt_keep_files.sh [--check]
set -u
Q=${QBT_HOME:-/home/qbt}; CONF=$Q/.config/qBittorrent/qBittorrent.conf; PASSF=${QBT_PASS:-/etc/qbt-webui.pass}; SAVE=${QBT_SAVE:-/etc/qbt-prefs-before-stopseed.json}
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$CONF" ] && [ -f "$PASSF" ] || die "qBittorrent לא מותקן בשרת הזה. להריץ בשרת שבו יורדים הטורנטים (שרת הקידוד)"
CK=$(mktemp); trap 'rm -f "$CK"' EXIT; chmod 600 "$CK"
PORT=$(grep -oP '^WebUI\\Port=\K\d+' "$CONF" | head -1); B="http://127.0.0.1:${PORT:-8080}/api/v2"
tr -d '\r\n' < "$PASSF" | curl -s -m 15 -c "$CK" -o /dev/null --data-urlencode username=admin --data-urlencode password@- "$B/auth/login"
prefs(){ curl -fsS -m 15 -b "$CK" "$B/app/preferences"; }
P=$(prefs 2>/dev/null) || die "לא הצלחתי להתחבר ל-qBittorrent. לא שיניתי כלום"
show(){ python3 -c '
import json,sys; p=json.load(sys.stdin); a=p.get("max_ratio_act")
print("כשטורנט מגיע לגבול:", {0:"נעצר, הקובץ נשאר ✅",1:"יורד מהרשימה, הקובץ נשאר",2:"ממשיך לזרוע",3:"נמחק יחד עם הקובץ ⚠️"}.get(a,a))
r=p.get("max_ratio") if p.get("max_ratio_enabled") else None; t=p.get("max_seeding_time") if p.get("max_seeding_time_enabled") else None
if r is not None and r>=0: print("  גבול העלאה: פי %g מגודל הקובץ" % r)
if t is not None and t>=0: print("  גבול זמן: %.1f ימים" % (t/1440))'; }
echo "── מה מוגדר עכשיו ──"; printf %s "$P" | show
echo; echo "── מה נמחק לאחרונה, לפי היומן ──"
L=$(find "$Q" -maxdepth 7 -name 'qbittorrent.log*' ! -name '*.gz' 2>/dev/null)
{ [ -n "$L" ] && cat $L; journalctl -u qbittorrent-nox --since "-30 days" --no-pager -o cat 2>/dev/null; } | grep -aiE 'remov|delet|reached the' | grep -aviE 'temp|\.parts|trackers? ' | awk '!s[$0]++' | tail -25 | cut -c1-260 | grep . || echo "אין ביומן רישום של מחיקות"
echo; echo "── מה יש עכשיו ──"
curl -s -m 15 -b "$CK" "$B/torrents/info" | python3 -c '
import json,sys; n=0
for t in sorted(json.load(sys.stdin),key=lambda t:-t["size"])[:25]:
    n+=1; print("  %5.1fGB  %3d%%  הועלה פי %.2f  %s" % (t["size"]/1e9,t["progress"]*100,max(0,t["ratio"]),t["name"][:60]))
n or print("  הרשימה ריקה")'
D=$(printf %s "$P" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("save_path") or "/home/torrents")'); df -h "$D" 2>/dev/null | awk 'NR==2{print "  פנוי בדיסק: "$4" מתוך "$2}'
[ "${1:-}" = --check ] && exit 0
# גם בגיבוי ההגדרות הישן, כדי ששחזור ממנו לא יחזיר את המחיקה
[ -f "$SAVE" ] && python3 - "$SAVE" <<'P'
import json,os,sys
p=sys.argv[1]; d=json.load(open(p))
if d.get("max_ratio_act") in (1,3): d["max_ratio_act"]=0; t=p+".new"; json.dump(d,open(os.open(t,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600),"w")); os.replace(t,p)
P
echo; A=$(printf %s "$P" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("max_ratio_act"))')
case "$A" in 0|2) echo "✅ ההגדרה כבר לא מוחקת קבצים, אין מה לשנות. אם הקובץ שנעלם לא מופיע למעלה עם reached the … limit, המחיקה הגיעה ממקום אחר: שלח לי את כל הפלט"; exit 0;; esac
curl -fsS -m 15 -b "$CK" -o /dev/null --data-urlencode 'json={"max_ratio_act":0}' "$B/app/setPreferences" || die "השינוי נכשל"
P=$(prefs) || die "לא הצלחתי לוודא"; printf %s "$P" | python3 -c 'import json,sys; sys.exit(json.load(sys.stdin).get("max_ratio_act")!=0)' || die "השינוי לא נשמר"
echo "── אחרי התיקון ──"; printf %s "$P" | show
echo "✅ מעכשיו קבצים נמחקים רק כשמוחקים אותם ידנית."
