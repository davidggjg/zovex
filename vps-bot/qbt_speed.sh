#!/usr/bin/env bash
# ZOVEX · למה הטורנטים יורדים לאט, ותיקון מה שמאט. בלי הפעלה מחדש: הורדות ממשיכות, קבצים וקישורים לא משתנים.
#   sudo bash qbt_speed.sh            # בדיקה, ואז שאלה לפני כל שינוי
#   sudo bash qbt_speed.sh --check    # רק בדיקה
#   sudo bash qbt_speed.sh --revert   # חזרה למה שהיה
set -u
Q=${QBT_HOME:-/home/qbt}; CONF=$Q/.config/qBittorrent/qBittorrent.conf; PASSF=${QBT_PASS:-/etc/qbt-webui.pass}; OLD=${QBT_OLD:-/etc/qbt-speed-before.json}
die(){ echo "❌ $*" >&2; exit 1; }
[ "$EUID" -eq 0 ] || die "צריך sudo"
[ -f "$CONF" ] && [ -f "$PASSF" ] || die "qBittorrent לא מותקן בשרת הזה. להריץ בשרת הקידוד"
SVC=0; systemctl is-active --quiet qbt-noseed 2>/dev/null && SVC=1
export CONF PASSF OLD SVC
T=$(mktemp); trap 'rm -f "$T"' EXIT
cat > "$T" <<'PY'
import http.cookiejar,json,os,re,subprocess,sys,time,urllib.parse,urllib.request
E=os.environ; OLD=E["OLD"]; CAP=1024
m=re.search(r"^WebUI\\Port=(\d+)",open(E["CONF"]).read(),re.M); B="http://127.0.0.1:%s/api/v2"%(m.group(1) if m else 8080)
op=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def c(p,d=None): return op.open(B+p,urllib.parse.urlencode(d).encode() if d is not None else None,timeout=15).read().decode()
def svc(*a): subprocess.run(["systemctl",*a,"qbt-noseed"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    c("/auth/login",{"username":"admin","password":open(E["PASSF"]).read().strip()}); P=json.loads(c("/app/preferences"))
except Exception: sys.exit("❌ לא הצלחתי להתחבר ל-qBittorrent. לא שיניתי כלום")
setp=lambda d: c("/app/setPreferences",{"json":json.dumps(d)})
mode=sys.argv[1] if len(sys.argv)>1 else ""
if mode=="--revert":
    if not os.path.exists(OLD): sys.exit("אין מה להחזיר")
    o=json.load(open(OLD)); setp(o["prefs"])
    if o["svc"]: svc("enable","--now")
    os.remove(OLD); print("↩️  חזר למה שהיה"); sys.exit()
def info(): return json.loads(c("/torrents/info"))
def down(ts): return [t for t in ts if t.get("amount_left",0)>0]
MB=lambda b:"%.1fMB"%(b/1e6)
def avg(n=12):
    a=json.loads(c("/transfer/info"))["dl_info_data"]; time.sleep(n); return max(0,json.loads(c("/transfer/info"))["dl_info_data"]-a)/n
def cpu(): return [int(x) for x in open("/proc/stat").readline().split()[1:9]]
D=down(info()); print("בודקת 12 שניות..."); c0=cpu(); before=avg(); c1=cpu(); d=[b-a for a,b in zip(c0,c1)]; tot=sum(d) or 1; busy=100*(tot-d[3]-d[4])/tot; io=100*d[4]/tot; steal=100*d[7]/tot; D=down(info()); S=json.loads(c("/transfer/info"))
print("\n── מה יורד עכשיו ── ביחד %s בשנייה"%MB(before))
for t in D[:12]:
    st=t["state"]; why="ממתין בתור" if st.startswith("queued") else "מושהה" if st.startswith(("paused","stopped")) else "מחובר ל-%d מקורות מלאים"%t["num_seeds"]
    print("  %3d%%  %s/שנ׳  %s%s  %s"%(t["progress"]*100,MB(t["dlspeed"]),why,"  ⚠️ מוגבל" if t["up_limit"]==CAP else "",t["name"][:45]))
if not D: print("  שום דבר לא יורד כרגע")
fix=[]; new={}
if E["SVC"]=="1" or any(t["up_limit"]==CAP for t in D): fix.append("ההעלאה מוגבלת ל-1KB בזמן הורדה, וזה חונק גם את ההורדה עצמה → להסיר את המגבלה הזו")
if 0<P.get("up_limit",0)<102400: fix.append("ההעלאה הכללית מוגבלת ל-%dKB → להעלות ל-12MB בשנייה"%(P["up_limit"]//1024)); new["up_limit"]=12*1024*1024
if P.get("dl_limit",0)>0: fix.append("יש תקרת הורדה כללית של %s בשנייה → להסיר"%MB(P["dl_limit"])); new["dl_limit"]=0
print("\n── השרת עצמו ──")
def line():
    try:
        q=urllib.request.Request(E.get("SPEED_URL","https://speed.cloudflare.com/__down?bytes=100000000"),headers={"User-Agent":"curl/8"}); n=0; t0=None
        with urllib.request.urlopen(q,timeout=6) as f:
            t0=time.time()
            while time.time()-t0<5:
                b=f.read(1<<16)
                if not b: break
                n+=len(b)
        return n/max(.01,time.time()-t0)
    except Exception: return None
L=line(); print("  קו האינטרנט, מה שפנוי עכשיו: "+(MB(L)+" בשנייה" if L else "לא הצלחתי למדוד"))
print("  מעבד עסוק: %.0f%% · מחכה לדיסק: %.0f%%%s"%(busy,io," · הספק לוקח מהמעבד: %.0f%%"%steal if steal>3 else ""))
if io>25: print("  ⚠️ הדיסק עמוס, וזה יכול להאט הורדות")
if busy>85: print("  ⚠️ המעבד עמוס (למשל בגלל קידוד), וזה יכול להאט הורדות")
print("\n── מה מאט ──"); print("\n".join("  • "+f for f in fix) or "  לא נמצאה הגבלה שלנו שמאטה")
q=sum(t["state"]=="queuedDL" for t in D)
if q: print("  לידיעה: %d ממתינים, כי יורדים רק %s ביחד (כדי לשמור על הדיסק)"%(q,P.get("max_active_downloads")))
if S.get("connection_status")!="connected": print("  לידיעה: אף מקור לא הצליח להתחבר אלינו מבחוץ (פורט %s כנראה סגור). זה יכול להאט, ולא נגעתי בזה"%P.get("listen_port"))
if any(t["num_seeds"]<3 and not t["state"].startswith(("queued","paused","stopped")) for t in D): print("  לידיעה: לטורנט עם 0 עד 2 מקורות אין הרבה מה לעשות, הוא תלוי בהם")
if mode=="--check" or not fix: sys.exit()
try: a=open("/dev/tty").readline if mode!="--yes" else None
except OSError: a=None; sys.exit("לא שיניתי כלום: אין מסך לשאול בו")
if a:
    print("\nלתקן? ההורדות ממשיכות, ומה שיורד יעלה לאחרים תוך כדי. [y/N] ",end="",flush=True)
    if a().strip().lower() not in("y","yes","כ","כן"): sys.exit("לא שיניתי כלום")
if not os.path.exists(OLD): json.dump({"svc":E["SVC"]=="1","prefs":{k:P[k] for k in("up_limit","dl_limit")}},open(OLD,"w"))
if E["SVC"]=="1": svc("disable","--now")
if new: setp(new)
h=[t["hash"] for t in info() if t["up_limit"]==CAP]
if h: c("/torrents/setUploadLimit",{"hashes":"|".join(h),"limit":0})
if any(t["up_limit"]==CAP for t in info()): sys.exit("❌ המגבלה לא ירדה. שלח לי את הפלט")
print("✅ המגבלות הוסרו")
if D: print("מחכה חצי דקה ומודדת שוב..."); time.sleep(18); n=avg(); print("לפני: %s בשנייה · אחרי: %s בשנייה"%(MB(before),MB(n)))
PY
python3 "$T" "$@"
