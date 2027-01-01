#!/usr/bin/env bash
# ZOVEX · מה קרה לשרת סביב תקיעה. רק קורא את היומן, לא משנה כלום ולא מפעיל מחדש.
#   sudo bash why_stuck.sh [משעה] [עד שעה]      ברירת מחדל: 12:00 12:55, שעון השרת
set -u
A=${1:-12:00}; B=${2:-12:55}; D=~/zv-tools; O=~/zovex-why.txt; SVC=zovex-bot
timeout 40 journalctl -u $SVC --since "$(date +%F) $A" --until "$(date +%F) $B" --no-pager -o short-iso 2>/dev/null | python3 -c '
import sys, re
from collections import Counter, defaultdict
mins, t_all, t_bad, urls, ips, ev, last, who = defaultdict(Counter), Counter(), Counter(), Counter(), Counter(), [], {}, Counter()
def hide(s):
    s = re.sub(r"\d{8,}:[\w-]{30,}", "<טוקן>", s); s = re.sub(r"(?i)((?:sig|token|password|api_key|exp)=)[^& \"]+", r"\1…", s)
    return re.sub(r"(\d{1,3}\.\d{1,3})\.\d{1,3}\.\d{1,3}", r"\1.x.x", s)
def shape(s): return re.sub(r"\d+", "#", re.sub(r"bot_?\d+|user_?\w+", "<בוט>", hide(s)))[:150]
n = 0
for l in sys.stdin:
    m = re.match(r"\S*T(\d\d:\d\d):\S+ \S+ ([^:\[]+)(?:\[\d+\])?: (.*)", l)
    if not m: continue
    n += 1; t, prog, s = m[1], m[2], m[3]; c = mins[t]; c["שורות"] += 1
    if prog.startswith("systemd"): ev.append(t + " " + hide(s)[:150]); continue
    r = re.search(r"([\d.a-fA-F:]+):\d+ - \"(\w+) (\S+) HTTP/[\d.]+\" (\d+)", s)
    if r:
        c["בקשות"] += 1; p = re.sub(r"/-?\d+", "/#", r[3].split("?")[0]); p = "/".join(p.split("/")[:4]); urls[r[2] + " " + p] += 1; ips[r[1]] += 1; continue
    s2 = re.sub(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ \| ", "", s); k = shape(s2); t_all[k] += 1
    if "Connecting to" in s2: c["חיבורים"] += 1
    if re.search(r"(?i)error|exception|warning|traceback|timeout|flood", s2): t_bad[k] += 1; c["אזהרות"] += 1
    if re.search(r"All systems ready|mutate:|import:|גיבוי|Watchdog|watchdog|pool מחומם|חסימ", s2) and len(ev) < 60: ev.append(t + " " + hide(s2)[:150])
if not n: sys.exit("אין יומן לשעות האלה")
print(f"━━ {n} שורות\n\n① הפעלות ואירועים"); print("\n".join(ev[:28]) or "אין")
print("\n② דקה אחרי דקה"); K = ["בקשות", "חיבורים", "אזהרות", "שורות"]; print("שעה   " + "  ".join(K))
for t in sorted(mins): print(t, "  ".join(str(mins[t][k]).rjust(len(k)) for k in K))
print("\n③ אזהרות ושגיאות נפוצות"); [print(f"{v:6} {k}") for k, v in t_bad.most_common(14)]
print("\n④ הודעות נפוצות"); [print(f"{v:6} {k}") for k, v in t_all.most_common(8)]
print("\n⑤ מה ביקשו"); [print(f"{v:6} {k}") for k, v in urls.most_common(10)]
T = sum(ips.values()); print("\n⑥ כמה כתובות:", len(ips), "· הגדולות:", ", ".join(f"{hide(i)} {v*100//max(T,1)}%" for i, v in ips.most_common(3)))
' 2>&1 | tee "$O"
echo; echo "━━ עכשיו"; P=$(systemctl show -p MainPID --value $SVC)
curl -s -m 8 -o /dev/null -w 'תשובה %{http_code} תוך %{time_total} שניות\n' http://127.0.0.1:8000/ping
echo "עומס $(cut -d' ' -f1 /proc/loadavg) · מעבד $(top -b -n2 -d1 -p "$P" | tail -1 | awk '{print $9}')% · דיסק $(df -h / | awk 'NR==2{print $5" מלא, פנוי "$4}')"
echo; echo "━━ מה תופס את הדיסק"; timeout 25 du -xh --max-depth=3 /opt /var /root /home /tmp 2>/dev/null | sort -rh | grep -E '^[0-9.]+G' | head -14
# כלי שמראה איפה הקוד עומד, מוכן לפעם הבאה (rescue.sh ישתמש בו). נשמר בתיקייה בלבד, לא מותקן במערכת
if [ ! -x $D/py-spy ]; then mkdir -p $D; timeout 30 python3 - "$D" <<'P' || echo "הכלי לפעם הבאה לא ירד"
import json, sys, urllib.request as u, zipfile, io, hashlib, os, platform
j = json.load(u.urlopen("https://pypi.org/pypi/py-spy/json", timeout=10))
f = next(x for x in j["urls"] if x["filename"].endswith(".whl") and "manylinux" in x["filename"] and platform.machine() in x["filename"])
b = u.urlopen(f["url"], timeout=20).read(); assert hashlib.sha256(b).hexdigest() == f["digests"]["sha256"]
z = zipfile.ZipFile(io.BytesIO(b)); n = next(x for x in z.namelist() if x.endswith("/py-spy"))
open(sys.argv[1] + "/py-spy", "wb").write(z.read(n)); os.chmod(sys.argv[1] + "/py-spy", 0o700)
P
fi
[ -x $D/py-spy ] && echo && echo "━━ איפה הקוד עומד עכשיו" && timeout 10 $D/py-spy dump --pid "$P" 2>&1 | awk -v p="$P" '/^Thread/{f=($2==p || /MainThread/)} f' | head -8
echo; echo "לא שיניתי כלום בשרת."
