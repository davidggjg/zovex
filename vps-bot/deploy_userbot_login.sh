#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · הוספת חשבונות טלגרם לבריכה מהפאנל (5 לחיצות על הלוגו).
# פירוט ואבטחה: add_userbot_login.py (מוטמע כאן במלואו).
#
#   sudo bash deploy_userbot_login.sh              # התקנה + קביעת סיסמה
#   sudo bash deploy_userbot_login.sh --password   # רק החלפת הסיסמה הנסתרת
#   sudo bash deploy_userbot_login.sh --rollback
# ─────────────────────────────────────────────────────────────────────────────
set -u
SVC=zovex-bot
DIR=/opt/zovex-bot
LIVE="$DIR/main.py"
PANEL="$DIR/admin.html"
GATE="$DIR/data/userbot_gate.json"
PY="$DIR/venv/bin/python"
API="http://127.0.0.1:8000"
PATCH=$(mktemp /tmp/ubl_XXXX.py)
trap 'rm -f "$PATCH"' EXIT
die() { echo "❌ $*" >&2; exit 1; }
wait_up() { for _ in $(seq 1 80); do curl -fsS -m 3 "$API/ping" >/dev/null 2>&1 && return 0; sleep 3; done; return 1; }
[ -f "$LIVE" ] || die "$LIVE לא קיים"
[ -x "$PY" ] || PY=python3

cat > "$PATCH" <<'ZOVEX_UBL_PATCH'
#!/usr/bin/env python3
# ─────────────────────────────────────────────────────────────────────────────
# ZOVEX · הוספת חשבון טלגרם (userbot) לבריכה ישירות מהפאנל — בלי SSH ובלי
# להעתיק session string ביד.
#
# בפאנל: 5 לחיצות על "ZOVEX · ניהול" → סיסמה נסתרת → מספר טלפון → קוד
# אימות → (סיסמת 2FA אם יש). השרת מתחבר, יוצר את ה-session, מעלה את
# החשבון לבריכה ושומר אותו ב-stream_bots.txt. ה-session לא נשלח לדפדפן
# בשום שלב — הדפדפן מקבל רק "נוסף" + שם החשבון.
#
# אבטחה:
#   · כל קריאה דורשת גם את סיסמת הפאנל הראשית (אדמין) וגם את "השער".
#   · השער נפתח בסיסמה נסתרת שנשמרת בשרת כ-PBKDF2-SHA256 (300k סבבים,
#     salt אקראי) ב-data/userbot_gate.json בהרשאות 600. היא לא בקוד ולא
#     בגיט. 5 כישלונות מאותו IP → נעילה ל-15 דקות; 15 כישלונות בשעה מכל
#     ה-IP-ים יחד → נעילה כללית לשעה.
#   · השער הוא טוקן אקראי בזיכרון בלבד, קשור ל-IP, ופג אחרי 10 דקות.
#   · התחברות ממתינה פגה אחרי 5 דקות; 3 ניסיונות קוד ו-3 ניסיונות 2FA,
#     לכל היותר 2 התחברויות במקביל.
#   · אם החשבון כבר בבריכה או לא עלה — ה-session החדש מבוטל (log_out)
#     ולא נשאר מחובר סתם.
#   · stream_bots.txt נכתב בהרשאות 600. מספר הטלפון לא נרשם ללוג במלואו.
#
#   python3 add_userbot_login.py [main.py] [admin.html]
#   python3 add_userbot_login.py --check
#   python3 add_userbot_login.py --revert
# ─────────────────────────────────────────────────────────────────────────────
import os
import py_compile
import shutil
import sys
import time

args = [a for a in sys.argv[1:] if not a.startswith("--")]
MAIN = args[0] if len(args) > 0 else "/opt/zovex-bot/main.py"
PANEL = args[1] if len(args) > 1 else "/opt/zovex-bot/admin.html"
CHECK = "--check" in sys.argv
REVERT = "--revert" in sys.argv
TAG = "[userbot_login]"
BAK = ".bak_userbot_login"

MAIN_ANCHOR = "class PoolPwReq(BaseModel):"
MAIN_BLOCK = r'''# ── [userbot_login] הוספת חשבון (userbot) לבריכה מתוך הפאנל ─────────────────
# 5 לחיצות על הלוגו → סיסמה נסתרת → טלפון → קוד → 2FA. ה-session נוצר ונשמר
# בשרת בלבד ולעולם לא נשלח לדפדפן. פירוט מלא ב-add_userbot_login.py.
import hashlib as _ubl_hl
import secrets as _ubl_sec

UBL_GATE_FILE = DATA_DIR / "userbot_gate.json"
UBL_GATE_TTL = 600
UBL_LOGIN_TTL = 300
UBL_MAX_FAILS = 5
UBL_FAIL_WINDOW = 900
UBL_GLOBAL_MAX_FAILS = 15
UBL_MAX_PENDING = 2
_ubl_gates: dict = {}
_ubl_fails: dict = {}
_ubl_global_fails: list = []
_ubl_logins: dict = {}

def _ubl_gate_cfg():
    try:
        d = json.loads(UBL_GATE_FILE.read_text(encoding="utf-8"))
        return bytes.fromhex(d["salt"]), bytes.fromhex(d["hash"]), int(d.get("iter", 300000))
    except Exception:
        return None

def _ubl_mask(phone: str) -> str:
    return "…" + phone[-3:] if len(phone) > 3 else "…"

async def _ubl_reap():
    now = time.time()
    for k in [k for k, v in _ubl_gates.items() if v["exp"] < now]:
        _ubl_gates.pop(k, None)
    for lid in [k for k, v in _ubl_logins.items() if v["exp"] < now]:
        st = _ubl_logins.pop(lid, None)
        if st:
            try:
                await st["client"].disconnect()
            except Exception:
                pass

def _ubl_require_gate(request: Request, gate: str) -> str:
    ip = _client_ip(request)
    g = _ubl_gates.get(gate or "")
    if not g or g["ip"] != ip or g["exp"] < time.time():
        raise HTTPException(status_code=403, detail="הגישה פגה — פתח שוב")
    return ip

def _ubl_login(request: Request, gate: str, lid: str) -> dict:
    ip = _ubl_require_gate(request, gate)
    st = _ubl_logins.get(lid or "")
    if not st or st["ip"] != ip:
        raise HTTPException(status_code=400, detail="ההתחברות פגה — התחל מחדש")
    return st

async def _ubl_drop(lid: str, logout: bool = False):
    st = _ubl_logins.pop(lid, None)
    if st:
        try:
            if logout:
                await st["client"].log_out()
            else:
                await st["client"].disconnect()
        except Exception:
            pass

class UblUnlockReq(BaseModel):
    password: str
    gate_password: str

class UblStepReq(BaseModel):
    password: str
    gate: str = ""
    login_id: str = ""
    phone: str = ""
    code: str = ""
    pw2: str = ""

@api.post("/pool/ub/unlock")
async def ubl_unlock(req: UblUnlockReq, request: Request):
    check_panel_password(request, req.password)
    await _ubl_reap()
    ip = _client_ip(request)
    now = time.time()
    _ubl_global_fails[:] = [t for t in _ubl_global_fails if now - t < 3600]
    if len(_ubl_global_fails) >= UBL_GLOBAL_MAX_FAILS:
        raise HTTPException(status_code=429, detail="נעול זמנית — נסה שוב מאוחר יותר")
    fails = [t for t in _ubl_fails.get(ip, []) if now - t < UBL_FAIL_WINDOW]
    _ubl_fails[ip] = fails
    if len(fails) >= UBL_MAX_FAILS:
        raise HTTPException(status_code=429, detail="יותר מדי ניסיונות — נסה שוב בעוד 15 דקות")
    cfg = _ubl_gate_cfg()
    if not cfg:
        raise HTTPException(status_code=503, detail="לא הוגדרה סיסמה בשרת")
    salt, want, it = cfg
    got = _ubl_hl.pbkdf2_hmac("sha256", (req.gate_password or "").encode("utf-8", "surrogatepass"), salt, it)
    if not hmac.compare_digest(got, want):
        fails.append(now)
        _ubl_fails[ip] = fails
        _ubl_global_fails.append(now)
        log.warning("userbot_login: סיסמה נסתרת שגויה מ-%s (%d/%d)", ip, len(fails), UBL_MAX_FAILS)
        await asyncio.sleep(1.0)
        raise HTTPException(status_code=401, detail="שגוי")
    _ubl_fails.pop(ip, None)
    tok = _ubl_sec.token_urlsafe(32)
    _ubl_gates[tok] = {"ip": ip, "exp": now + UBL_GATE_TTL}
    log.info("userbot_login: שער נפתח מ-%s", ip)
    return {"gate": tok, "ttl": UBL_GATE_TTL}

@api.post("/pool/ub/start")
async def ubl_start(req: UblStepReq, request: Request):
    check_panel_password(request, req.password)
    await _ubl_reap()
    ip = _ubl_require_gate(request, req.gate)
    phone = "".join(ch for ch in (req.phone or "") if ch.isdigit() or ch == "+")
    if phone.startswith("05") and len(phone) == 10:      # 05X → +9725X
        phone = "+972" + phone[1:]
    if not phone.startswith("+"):
        phone = "+" + phone
    if not (8 <= len(phone) - 1 <= 15):
        raise HTTPException(status_code=400, detail="מספר טלפון לא תקין")
    if len(_ubl_logins) >= UBL_MAX_PENDING:
        raise HTTPException(status_code=429, detail="יש כבר התחברות פתוחה — סיים או בטל אותה")
    lid = _ubl_sec.token_urlsafe(16)
    c = Client(f"ubl_{lid[:10]}", api_id=API_ID, api_hash=API_HASH,
               in_memory=True, no_updates=True, device_model="ZOVEX Server")
    try:
        await asyncio.wait_for(c.connect(), timeout=30)
        sent = await asyncio.wait_for(c.send_code(phone), timeout=30)
    except FloodWait as e:
        try:
            await c.disconnect()
        except Exception:
            pass
        raise HTTPException(status_code=429, detail=f"טלגרם ביקש להמתין {getattr(e, 'value', '?')} שניות")
    except Exception as e:
        try:
            await c.disconnect()
        except Exception:
            pass
        n = type(e).__name__
        msg = {"PhoneNumberInvalid": "מספר טלפון לא תקין",
               "PhoneNumberBanned": "המספר חסום בטלגרם",
               "PhoneNumberFlood": "יותר מדי בקשות קוד למספר הזה — נסה מחר"}.get(n, f"שליחת קוד נכשלה ({n})")
        log.warning("userbot_login: send_code ל-%s נכשל: %s", _ubl_mask(phone), n)
        raise HTTPException(status_code=400, detail=msg)
    _ubl_logins[lid] = {"client": c, "phone": phone, "hash": sent.phone_code_hash,
                        "ip": ip, "exp": time.time() + UBL_LOGIN_TTL,
                        "code_tries": 0, "pw_tries": 0, "stage": "code"}
    via = str(getattr(sent, "type", "") or "").split(".")[-1].upper()
    log.info("userbot_login: קוד נשלח ל-%s (%s)", _ubl_mask(phone), via)
    return {"login_id": lid, "via": via}

async def _ubl_finish(lid: str, st: dict):
    c = st["client"]
    try:
        me = await asyncio.wait_for(c.get_me(), timeout=15)
        uid = int(getattr(me, "id", 0) or 0)
        who = ("@" + me.username) if getattr(me, "username", None) else (me.first_name or "חשבון")
        if any(int(b.get("uid") or 0) == uid for b in _stream_bots if uid):
            await _ubl_drop(lid, logout=True)
            raise HTTPException(status_code=400, detail=f"{who} כבר בבריכה")
        sess = await asyncio.wait_for(c.export_session_string(), timeout=15)
    except HTTPException:
        raise
    except Exception as e:
        await _ubl_drop(lid, logout=True)
        raise HTTPException(status_code=400, detail=f"סיום ההתחברות נכשל ({type(e).__name__})")
    before = len(_stream_bots)
    err = await _start_one_pool_bot(f"live_{int(time.time())}", sess)
    if len(_stream_bots) <= before:
        await _ubl_drop(lid, logout=True)          # לא משאירים session יתום פתוח
        raise HTTPException(status_code=400, detail="החשבון לא עלה לבריכה — %s" % (err or "סיבה לא ידועה"))
    try:
        fd = os.open(str(STREAM_BOTS_FILE), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(sess + "\n")
        os.chmod(str(STREAM_BOTS_FILE), 0o600)
    except Exception as e:
        log.warning("userbot_login: שמירה ל-stream_bots.txt נכשלה: %s", type(e).__name__)
    await _ubl_drop(lid, logout=False)              # רק מנתק; ה-session ממשיך בבריכה
    sess = None
    log.info("userbot_login: %s (uid %s) נוסף לבריכה", who, uid)
    return {"ok": True, "who": who, "active": len(_stream_bots)}

@api.post("/pool/ub/code")
async def ubl_code(req: UblStepReq, request: Request):
    check_panel_password(request, req.password)
    await _ubl_reap()
    st = _ubl_login(request, req.gate, req.login_id)
    if st["stage"] != "code":
        raise HTTPException(status_code=400, detail="שלב לא נכון")
    code = "".join(ch for ch in (req.code or "") if ch.isdigit())
    if not (4 <= len(code) <= 8):
        raise HTTPException(status_code=400, detail="קוד לא תקין")
    st["code_tries"] += 1
    try:
        r = await asyncio.wait_for(st["client"].sign_in(st["phone"], st["hash"], code), timeout=30)
    except Exception as e:
        n = type(e).__name__
        if n == "SessionPasswordNeeded":
            st["stage"] = "pw"
            return {"need_2fa": True}
        if n == "PhoneCodeInvalid" and st["code_tries"] < 3:
            raise HTTPException(status_code=400, detail="קוד שגוי — נסה שוב (%d/3)" % st["code_tries"])
        await _ubl_drop(req.login_id)
        msg = {"PhoneCodeInvalid": "קוד שגוי 3 פעמים — התחל מחדש",
               "PhoneCodeExpired": "הקוד פג — התחל מחדש"}.get(n, f"ההתחברות נכשלה ({n})")
        raise HTTPException(status_code=400, detail=msg)
    if not hasattr(r, "id"):
        await _ubl_drop(req.login_id)
        raise HTTPException(status_code=400, detail="המספר לא רשום בטלגרם")
    return await _ubl_finish(req.login_id, st)

@api.post("/pool/ub/2fa")
async def ubl_2fa(req: UblStepReq, request: Request):
    check_panel_password(request, req.password)
    await _ubl_reap()
    st = _ubl_login(request, req.gate, req.login_id)
    if st["stage"] != "pw":
        raise HTTPException(status_code=400, detail="שלב לא נכון")
    if not req.pw2:
        raise HTTPException(status_code=400, detail="חסרה סיסמה")
    st["pw_tries"] += 1
    try:
        await asyncio.wait_for(st["client"].check_password(req.pw2), timeout=30)
    except Exception as e:
        n = type(e).__name__
        if n == "PasswordHashInvalid" and st["pw_tries"] < 3:
            raise HTTPException(status_code=400, detail="סיסמה שגויה — נסה שוב (%d/3)" % st["pw_tries"])
        await _ubl_drop(req.login_id)
        raise HTTPException(status_code=400, detail="סיסמה שגויה 3 פעמים — התחל מחדש"
                            if n == "PasswordHashInvalid" else f"ההתחברות נכשלה ({n})")
    return await _ubl_finish(req.login_id, st)

@api.post("/pool/ub/cancel")
async def ubl_cancel(req: UblStepReq, request: Request):
    check_panel_password(request, req.password)
    ip = _client_ip(request)
    st = _ubl_logins.get(req.login_id or "")
    if st and st["ip"] == ip:
        await _ubl_drop(req.login_id)
    g = _ubl_gates.get(req.gate or "")
    if g and g["ip"] == ip:
        _ubl_gates.pop(req.gate, None)
    return {"ok": True}
# ── [/userbot_login] ─────────────────────────────────────────────────────────

'''

H1_OLD = '<div class="toprow"><h1>ZOVEX <b>·</b> ניהול</h1>'
H1_NEW = ('<div class="toprow"><h1 id="ubTap" style="user-select:none;-webkit-user-select:none;'
          '-webkit-tap-highlight-color:transparent">ZOVEX <b>·</b> ניהול</h1>')

PANEL_BLOCK = r'''<!-- [userbot_login] -->
<style>#ubBox{position:fixed;inset:0;z-index:9000;background:rgba(0,0,0,.55);align-items:center;justify-content:center;padding:16px}#ubBox:not(.hidden){display:flex}#ubMsg.err,#ubMsg.ok{font-size:13px}</style>
<div id="ubBox" class="hidden">
 <div class="card" style="width:100%;max-width:420px;margin:0">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
   <h2 style="margin:0">הוספת חשבון לבריכה</h2>
   <button class="mini gray" onclick="ubClose()" aria-label="סגור">✕</button>
  </div>
  <div id="ubGate">
   <label>סיסמה</label>
   <input id="ubGatePw" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" onkeydown="if(event.key==='Enter')ubUnlock()">
   <button style="width:100%" onclick="ubUnlock()">המשך</button>
  </div>
  <div id="ubPhone" class="hidden">
   <label>מספר טלפון של החשבון</label>
   <input id="ubPhoneIn" type="tel" inputmode="tel" dir="ltr" placeholder="+9725XXXXXXXX" autocomplete="off" onkeydown="if(event.key==='Enter')ubStart()">
   <button style="width:100%" onclick="ubStart()">שלח קוד</button>
  </div>
  <div id="ubCode" class="hidden">
   <label>קוד האימות</label>
   <div class="muted" id="ubVia" style="margin-bottom:6px"></div>
   <input id="ubCodeIn" type="text" inputmode="numeric" dir="ltr" autocomplete="one-time-code" onkeydown="if(event.key==='Enter')ubCode()">
   <button style="width:100%" onclick="ubCode()">אמת</button>
  </div>
  <div id="ubPw" class="hidden">
   <label>סיסמת אימות דו-שלבי (2FA)</label>
   <input id="ubPwIn" type="password" autocomplete="off" onkeydown="if(event.key==='Enter')ubPw()">
   <button style="width:100%" onclick="ubPw()">התחבר</button>
  </div>
  <div id="ubDone" class="hidden">
   <div id="ubDoneMsg" class="ok" style="margin-bottom:10px"></div>
   <button style="width:100%" onclick="ubAgain()">הוסף חשבון נוסף</button>
  </div>
  <div id="ubMsg" style="margin-top:10px;min-height:18px"></div>
 </div>
</div>
<script>
(function(){
  var taps=0,t0=0,h=document.getElementById("ubTap");
  if(!h) return;
  h.addEventListener("click",function(){
    var n=Date.now(); if(n-t0>3000){taps=0;t0=n;}
    if(++taps>=5){taps=0;ubOpen();}
  });
})();
var UB={gate:"",lid:""};
function ubStep(id){["ubGate","ubPhone","ubCode","ubPw","ubDone"].forEach(function(x){
  document.getElementById(x).classList.toggle("hidden",x!==id);});
  var f={ubGate:"ubGatePw",ubPhone:"ubPhoneIn",ubCode:"ubCodeIn",ubPw:"ubPwIn"}[id];
  if(f) setTimeout(function(){document.getElementById(f).focus();},50);}
function ubSay(t,cls){var m=document.getElementById("ubMsg");m.className=cls||"muted";m.textContent=t||"";}
function ubClear(){["ubGatePw","ubPhoneIn","ubCodeIn","ubPwIn"].forEach(function(x){document.getElementById(x).value="";});}
function ubOpen(){UB={gate:"",lid:""};ubClear();ubSay("");
  document.getElementById("ubBox").classList.remove("hidden");ubStep("ubGate");}
async function ubPost(path,extra){
  var body=Object.assign({password:PASS,gate:UB.gate,login_id:UB.lid},extra||{});
  var r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  var d={};try{d=await r.json();}catch(e){}
  if(!r.ok){var e=new Error(d.detail||("שגיאה "+r.status));e.status=r.status;throw e;}
  return d;}
function ubFail(e){
  ubSay(e.message,"err");
  if(e.status===403){UB.gate="";UB.lid="";ubStep("ubGate");}
  else if(/התחל מחדש|פגה/.test(e.message)){UB.lid="";ubStep("ubPhone");}}
async function ubUnlock(){var el=document.getElementById("ubGatePw"),p=el.value;el.value="";
  if(!p)return; ubSay("בודק…");
  try{var d=await ubPost("/pool/ub/unlock",{gate_password:p});UB.gate=d.gate;ubSay("");ubStep("ubPhone");}
  catch(e){ubSay(e.message,"err");}}
async function ubStart(){var ph=document.getElementById("ubPhoneIn").value.trim();
  if(!ph)return; ubSay("שולח קוד…");
  try{var d=await ubPost("/pool/ub/start",{phone:ph});UB.lid=d.login_id;
    document.getElementById("ubVia").textContent=d.via==="APP"
      ?"הקוד נשלח לאפליקציית טלגרם, לצ'אט בשם Telegram"
      :(d.via==="SMS"?"הקוד נשלח ב-SMS":"הקוד נשלח");
    ubSay("");ubStep("ubCode");}
  catch(e){ubFail(e);}}
function ubDoneOk(d){ubClear();UB.lid="";
  document.getElementById("ubDoneMsg").textContent="נוסף: "+(d.who||"חשבון")+" · "+d.active+" פעילים בבריכה";
  ubSay("");ubStep("ubDone"); if(typeof loadPool==="function"){try{loadPool();}catch(e){}}}
async function ubCode(){var el=document.getElementById("ubCodeIn"),c=el.value.trim();
  if(!c)return; ubSay("מתחבר ומעלה לבריכה… (עד דקה)");
  try{var d=await ubPost("/pool/ub/code",{code:c});el.value="";
    if(d.need_2fa){ubSay("");ubStep("ubPw");return;} ubDoneOk(d);}
  catch(e){el.value="";ubFail(e);}}
async function ubPw(){var el=document.getElementById("ubPwIn"),p=el.value;el.value="";
  if(!p)return; ubSay("מתחבר ומעלה לבריכה… (עד דקה)");
  try{ubDoneOk(await ubPost("/pool/ub/2fa",{pw2:p}));}
  catch(e){ubFail(e);}}
function ubAgain(){UB.lid="";ubClear();ubSay("");ubStep("ubPhone");}
function ubClose(){var g=UB.gate,l=UB.lid;UB={gate:"",lid:""};ubClear();ubSay("");
  document.getElementById("ubBox").classList.add("hidden");
  if(g||l){fetch("/pool/ub/cancel",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({password:PASS,gate:g,login_id:l})}).catch(function(){});}}
</script>
<!-- [/userbot_login] -->
'''


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write_atomic(p, s):
    tmp = p + ".tmp_ubl"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(s)
    shutil.copymode(p, tmp)
    os.replace(tmp, p)


def main():
    for p in (MAIN, PANEL):
        if not os.path.exists(p):
            sys.exit(f"❌ {p} לא קיים")
    m, h = read(MAIN), read(PANEL)
    m_on, h_on = TAG in m, TAG in h

    if CHECK:
        print(f"main.py: {'מוחל' if m_on else 'לא מוחל'} · admin.html: {'מוחל' if h_on else 'לא מוחל'}")
        sys.exit(0 if (m_on and h_on) else 1)

    if REVERT:
        for p in (MAIN, PANEL):
            if os.path.exists(p + BAK):
                shutil.copy2(p + BAK, p)
                print(f"↩️  שוחזר {p}")
            else:
                print(f"⚠️  אין גיבוי ל-{p}")
        return

    if m_on and h_on:
        print("✅ כבר מוחל — אין מה לעשות")
        return

    if not m_on:
        if m.count(MAIN_ANCHOR) != 1:
            sys.exit("❌ העוגן ב-main.py לא נמצא (class PoolPwReq) — לא נגעתי בכלום")
        for need in ("def _start_one_pool_bot", "def check_panel_password", "def _client_ip",
                     "STREAM_BOTS_FILE", "FloodWait"):
            if need not in m:
                sys.exit(f"❌ main.py לא מכיל {need} — גרסה לא צפויה, לא נגעתי בכלום")
    if not h_on:
        if h.count(H1_OLD) != 1 or "</body>" not in h:
            sys.exit("❌ הכותרת או </body> לא נמצאו ב-admin.html — לא נגעתי בכלום")

    stamp = time.strftime("%Y%m%d_%H%M%S")
    if not m_on:
        shutil.copy2(MAIN, MAIN + BAK)
        new_m = m.replace(MAIN_ANCHOR, MAIN_BLOCK + MAIN_ANCHOR, 1)
        tmp = MAIN + ".check_ubl.py"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new_m)
        try:
            py_compile.compile(tmp, doraise=True)
        except py_compile.PyCompileError as e:
            os.remove(tmp)
            sys.exit(f"❌ main.py לא מתקמפל אחרי הטלאי — לא נגעתי בכלום\n{e}")
        os.remove(tmp)
        write_atomic(MAIN, new_m)
        print(f"✅ main.py עודכן (גיבוי: {MAIN + BAK})")
    if not h_on:
        shutil.copy2(PANEL, PANEL + BAK)
        new_h = h.replace(H1_OLD, H1_NEW, 1)
        i = new_h.rindex("</body>")
        new_h = new_h[:i] + PANEL_BLOCK + new_h[i:]
        write_atomic(PANEL, new_h)
        print(f"✅ admin.html עודכן (גיבוי: {PANEL + BAK})")
    _ = stamp


if __name__ == "__main__":
    main()
ZOVEX_UBL_PATCH

set_password() {
  local a b
  echo "קבע את הסיסמה הנסתרת (לא תוצג על המסך):"
  read -r -s -p "  סיסמה: " a; echo
  read -r -s -p "  שוב:   " b; echo
  [ -n "$a" ] || die "סיסמה ריקה"
  [ "$a" = "$b" ] || die "הסיסמאות לא תואמות"
  [ ${#a} -ge 10 ] || die "לפחות 10 תווים"
  mkdir -p "$DIR/data"
  UBL_PW="$a" "$PY" - "$GATE" <<'PYH' || die "שמירת הסיסמה נכשלה"
import hashlib, json, os, sys
it = 300000
salt = os.urandom(16)
h = hashlib.pbkdf2_hmac("sha256", os.environ["UBL_PW"].encode("utf-8"), salt, it)
p = sys.argv[1]
fd = os.open(p + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump({"salt": salt.hex(), "hash": h.hex(), "iter": it}, f)
os.replace(p + ".tmp", p)
os.chmod(p, 0o600)
PYH
  unset a b
  echo "✅ הסיסמה נשמרה מוצפנת (PBKDF2) ב-$GATE"
}

case "${1:-}" in
  --rollback)
    "$PY" "$PATCH" "$LIVE" "$PANEL" --revert || die "השחזור נכשל"
    systemctl restart "$SVC"; wait_up && echo "✅ שוחזר" || echo "⚠️ שוחזר, אבל /ping לא ענה"
    exit 0 ;;
  --password)
    set_password; echo "תקף מיד, בלי restart."; exit 0 ;;
esac

echo "① מחיל את הטלאי"
"$PY" "$PATCH" "$LIVE" "$PANEL" || die "לא הוחל — שום דבר לא השתנה"
[ -f "$GATE" ] || set_password
[ -f "$DIR/stream_bots.txt" ] && chmod 600 "$DIR/stream_bots.txt"

echo "② מפעיל מחדש"
systemctl restart "$SVC" || die "restart נכשל"
if ! wait_up; then
  echo "⚠️ /ping לא ענה — משחזר אוטומטית"
  "$PY" "$PATCH" "$LIVE" "$PANEL" --revert
  systemctl restart "$SVC"; wait_up && die "שוחזר לגרסה הקודמת" || die "שוחזר, אבל /ping עדיין לא עונה"
fi

echo "③ בודק שהנתיב החדש קיים"
code=$(curl -s -o /dev/null -w "%{http_code}" -m 10 -X POST "$API/pool/ub/unlock" \
  -H 'Content-Type: application/json' -d '{"password":"x","gate_password":"x"}')
case "$code" in
  401|403|429) echo "✅ פעיל (תשובה $code לסיסמה שגויה — כצפוי)";;
  *) echo "⚠️ תשובה לא צפויה: $code";;
esac
echo
echo "✅ מוכן. בפאנל: 5 לחיצות מהירות על \"ZOVEX · ניהול\"."
