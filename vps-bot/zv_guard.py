# -*- coding: utf-8 -*-
"""zv_guard — שכבת ההגנה על המדיה: סשן-ניגון, מניפסט אטום והצפנה קשורת-מכשיר.

הרעיון במשפט אחד: הצופה לא מקבל יותר כתובת ישירה לקובץ. הוא פותח **סשן
ניגון** מול השרת, מקבל מניפסט שתקף רק לסשן הזה, והמקטעים מוצפנים במפתח
שנגזר מה-handshake של ‎zv_tokens‎ — מפתח שלעולם לא עובר ברשת.

למה זה חזק יותר מ-AES-128 של HLS:
  ב-HLS רגיל המפתח יושב מאחורי ‎#EXT-X-KEY:URI=...‎, ו-yt-dlp פשוט מוריד
  אותו יחד עם המקטעים. כאן אין URI של מפתח בכלל. המפתח נגזר אצל הלקוח מתוך
  המפתח הפרטי שנולד ב-WebCrypto כ-non-extractable (או ב-Android Keystore),
  ולכן אי אפשר להעתיק אותו החוצה — גם לא מ-DevTools.
      K_media = HMAC-SHA256(מפתח-הסשן, "zvx-media/v1/" + ps)
      IV_seg  = HMAC-SHA256(K_media, "zvx-iv/v1/" + שם-המקטע)[:16]
      המקטע   = AES-256-CTR(K_media, IV_seg)
  הפענוח אצל הלקוח קורה ב-response filter של Shaka, כלומר הבייטים מפוענחים
  רק רגע לפני MSE. ל-‎<video>‎ יש blob, אין URL, ואין מה לשמור-בשם.

ארבע שכבות, כל אחת עצמאית:
  1. סשן-ניגון  — ‎POST /px/open‎ קושר פריט ⇄ מכשיר ⇄ IP ⇄ UA ⇄ זמן.
  2. מניפסט אטום — שמות המקטעים הם HMAC לכל סשן. כתובת שהודלפה חסרת ערך.
  3. חלון זוחל  — מקטע מאושר רק בסביבת מיקום-הניגון, עם תקרת קצב וסך-הכל.
  4. הצפנה      — AES-256-CTR במפתח קשור-מכשיר (למעלה).

מצבים: off / monitor (רק מודד ורושם) / enforce (חוסם). לכל פלטפורמה בנפרד,
כדי שאפשר יהיה לאכוף על האתר בזמן שאפליקציית אנדרואיד עוד לא עודכנה.

מה זה **לא** פותר: הקלטת מסך. שום הגנה שאינה Widevine L1 עם HDCP לא עוצרת
אותה, וגם היא לא עוצרת מצלמה מול המסך. בשביל זה יש סימן-מים פורנזי (ראו
ZVX-GUARD.md) — הוא לא מונע, הוא מזהה את המדליף.
"""
import asyncio, base64, hashlib, hmac, json, logging, os, re, secrets, time
from typing import Optional

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

log = logging.getLogger("zv_guard")

DIR = os.environ.get("ZV_GUARD_DIR", os.path.dirname(os.path.abspath(__file__)))
CFG_FILE = os.path.join(DIR, "zv_guard_cfg.json")

# ── כוונונים ────────────────────────────────────────────────────────────────
# WINDOW: כמה מקטעים קדימה מותר למשוך מעבר למיקום הניגון. 12 מקטעים ×4ש
# ≈ 48 שניות באפר — יותר ממה ש-Shaka מבקש כברירת מחדל (30ש), ולכן צופה אמיתי
# לא נתקל בזה אף פעם. מוריד את תקרת ההורדה של גנב מ"הקובץ כולו בבת אחת"
# ל"בערך בקצב צפייה".
WINDOW       = int(os.environ.get("ZVX_WINDOW", "12"))
# RATE: תקרת מקטעים לשנייה כפול משך-מקטע. 4.0 = פי 4 מזמן-אמת. מספיק לכל
# קפיצה וחיפוש של צופה, ומאריך העתקה של סרט שעתיים ל-30 דקות לפחות.
RATE         = float(os.environ.get("ZVX_RATE", "4.0"))
# OVER: כמה אחוז מעבר לגודל הקובץ מותר לסשן אחד. צפייה רגילה עם קפיצות
# מגיעה ל-110% לכל היותר; 150% חוסם "להוריד פעמיים באותו סשן".
OVER         = float(os.environ.get("ZVX_OVER", "1.5"))
TTL          = int(os.environ.get("ZVX_TTL", "21600"))        # 6 שעות לסשן
MAX_PER_DEV  = int(os.environ.get("ZVX_MAX_PER_DEV", "3"))    # ניגון במקביל
MAX_SESS     = int(os.environ.get("ZVX_MAX_SESS", "4000"))
STRIKES      = int(os.environ.get("ZVX_STRIKES", "3"))        # עד שהסשן נהרג
INTERNAL     = os.environ.get("ZVX_INTERNAL", "http://127.0.0.1:8000")
SEG_DUR      = float(os.environ.get("ZVX_SEG_DUR", "4.0"))    # ברירת מחדל

PLATS = ("web", "android", "pc")

# נתיבי המדיה הישירים. ב-enforce הם נחסמים ללקוח שלא עבר ‎/px/open‎ —
# כך שהחתימה שבקטלוג מפסיקה להיות "קישור להורדה" והופכת לכרטיס-כניסה בלבד.
DIRECT_RE = re.compile(r"^/(?:stream|fs|vf|vh|vt)/(-?\d+)/(\d+)")

# סוכני-משתמש של כלי העתקה מוכרים. זו לא הגנה — זו הסרת-רעש: מי שמחליף UA
# עדיין נתקל בחלון, בקצב ובהצפנה. אבל 90% מהניסיונות הם הכלים האלה as-is.
RIPPER_UA = re.compile(
    r"yt-dlp|youtube-?dl|ffmpeg|libav|n_m3u8dl|m3u8dl|streamlink|aria2|wget|"
    r"curl/|python-requests|httpie|okhttp/[1-3]|idm|internet ?download|jdownloader|"
    r"hlsdl|vlc/|lavf|gopeed|motrix|xdm|free ?download ?manager|axel|httrack",
    re.I)

_CFG_DEFAULT = {
    # per-platform mode: off / monitor / enforce
    "mode": {"web": "monitor", "android": "off", "pc": "off"},
    "encrypt": True,        # AES-256-CTR על המקטעים
    "block_ripper_ua": True,
    "require_origin": True, # בקשת מדיה מדפדפן חייבת Origin/Sec-Fetch תואמים
    "watermark": True,      # הטבעת מזהה-סשן במניפסט (פורנזי)
}

CFG = dict(_CFG_DEFAULT)
PS: dict = {}               # ps → סשן ניגון
_dev_count: dict = {}       # device/sid → כמה סשנים פתוחים
STATS = {"open": 0, "seg": 0, "deny": {}, "killed": 0, "blocked_direct": 0}
_lock = asyncio.Lock()
_http: Optional[httpx.AsyncClient] = None


# ── עזר ─────────────────────────────────────────────────────────────────────
def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _deny(bucket: str):
    STATS["deny"][bucket] = STATS["deny"].get(bucket, 0) + 1


def _load_cfg():
    global CFG
    try:
        with open(CFG_FILE, encoding="utf-8") as f:
            d = json.load(f)
        merged = dict(_CFG_DEFAULT)
        merged.update({k: v for k, v in d.items() if k in _CFG_DEFAULT})
        if isinstance(d.get("mode"), dict):
            m = dict(_CFG_DEFAULT["mode"])
            m.update({k: v for k, v in d["mode"].items()
                      if k in PLATS and v in ("off", "monitor", "enforce")})
            merged["mode"] = m
        CFG = merged
    except FileNotFoundError:
        pass
    except Exception as e:
        log.warning("zv_guard: קריאת הגדרות נכשלה (%s) — ברירות מחדל", e)


def _save_cfg():
    try:
        tmp = CFG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(CFG, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CFG_FILE)
    except Exception as e:
        log.warning("zv_guard: שמירת הגדרות נכשלה - %s", e)


def mode_for(plat: str) -> str:
    return (CFG.get("mode") or {}).get(plat or "web", "off")


# זיהוי פלטפורמה. **לא** לפי "android" ב-UA: המחרוזת הזאת נמצאת בכל דפדפן
# נייד (Chrome על אנדרואיד), וסיווג שגוי שלו כ"אפליקציה" היה מכבה עליו את
# ההגנה לגמרי. המקור היחיד שאפשר לסמוך עליו הוא ‎plat‎ שהוכרז ב-handshake
# של zv_tokens ונקשר למפתח. בלי סשן: כותרת מפורשת של האפליקציה, או ‎okhttp‎
# (לקוח HTTP של אנדרואיד שאינו דפדפן) — וכל השאר הוא "web".
def _plat_hint(headers) -> str:
    app = (headers.get("x-zv-app") or "").strip().lower()
    if app in PLATS:
        return app
    if "okhttp" in (headers.get("user-agent") or "").lower():
        return "android"
    return "web"


def _plat_of(request: Request, zv_sess: Optional[dict]) -> str:
    if zv_sess and zv_sess.get("plat") in PLATS:
        return zv_sess["plat"]
    return _plat_hint(request.headers)


# ── מפתחות ──────────────────────────────────────────────────────────────────
# את מפתח-המדיה גוזרים מתוך מפתח ה-HMAC של ‎zv_tokens‎, בלי לגעת ב-handshake
# ובלי להוסיף סיבוב רשת: שני הצדדים כבר מחזיקים אותו, ואף צד לא שולח אותו.
# הלקוח: crypto.subtle.sign("HMAC", sessionKey, "zvx-media/v1/" + ps).
def _media_key(sess_key: bytes, ps: str) -> bytes:
    return hmac.new(sess_key, f"zvx-media/v1/{ps}".encode(), hashlib.sha256).digest()


def _seg_iv(mkey: bytes, name: str) -> bytes:
    return hmac.new(mkey, f"zvx-iv/v1/{name}".encode(), hashlib.sha256).digest()[:16]


def _seg_name(url_key: bytes, i: int) -> str:
    """שם אטום למקטע. 22 תווים = 132 ביט — לא ניחוש ולא ספירה."""
    return _b64u(hmac.new(url_key, f"seg/{i}".encode(), hashlib.sha256).digest())[:22]


def _ctr_encrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    """AES-256-CTR. סימטרי: אותה פונקציה מצפינה ומפענחת.

    CTR ולא CBC כי אין ריפוד ואין שינוי באורך — המקטע נשאר בדיוק באותו
    גודל, ולכן ‎Content-Length‎, בקשות Range והבאפר של Shaka לא זזים."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    c = Cipher(algorithms.AES(key), modes.CTR(iv)).encryptor()
    return c.update(data) + c.finalize()


# ── התקנה ───────────────────────────────────────────────────────────────────
def install(api, check_panel_password, client_ip, is_local_request,
            stream_sig, zv_tokens=None):
    """מחברים ל-main.py. ‎stream_sig(chat, msg, exp)‎ — אותה חתימה של main,
    כדי שהשרת יוכל למשוך את המקטע מעצמו דרך הנתיב הפנימי."""
    _load_cfg()

    def _sessions():
        """טבלת הסשנים של zv_tokens, אם המודול נטען. בלעדיה אין קשירת-מכשיר
        ואין מפתח — ואז הגארד עובד בלי הצפנה (שכבות 1–3 בלבד)."""
        return getattr(zv_tokens, "SES", {}) if zv_tokens else {}

    def _zv_sess(request: Request):
        sid = request.headers.get("x-zv-s") or ""
        s = _sessions().get(sid) if sid else None
        if s and s.get("exp", 0) < time.time():
            return sid, None
        return sid, s

    async def _client() -> httpx.AsyncClient:
        global _http
        if _http is None:
            # timeout ארוך: מקטע ראשון מטלגרם יכול לקחת שניות.
            _http = httpx.AsyncClient(base_url=INTERNAL, timeout=httpx.Timeout(90.0),
                                      follow_redirects=False)
        return _http

    # ── בקשת פתיחה ──────────────────────────────────────────────────────
    class OpenReq(BaseModel):
        chat: int
        msg: int
        route: str = "vh"            # vh / vt
        exp: int = 0
        sig: str = ""

    @api.post("/px/open")
    async def px_open(req: OpenReq, request: Request):
        """פותח סשן ניגון ומחזיר כתובת מניפסט ייחודית לסשן."""
        sid, zs = _zv_sess(request)
        plat = _plat_of(request, zs)
        mode = mode_for(plat)
        if mode == "off":
            raise HTTPException(404, "not found")
        if req.route not in ("vh", "vt"):
            raise HTTPException(400, "route לא נתמך")

        # קשירת-מכשיר. בלי סשן ‎zv_tokens‎ אין מפתח להצפנה, ולכן ב-enforce
        # דורשים אותו; ב-monitor ממשיכים בלי הצפנה כדי לא לשבור כלום.
        if not zs:
            _deny("no_device")
            if mode == "enforce":
                return JSONResponse({"zv": "reauth", "detail": "נדרש אימות מכשיר"},
                                    status_code=401)

        ip = client_ip(request)
        ua = (request.headers.get("user-agent") or "")[:120]
        dev = sid or f"ip:{ip}|{hashlib.sha256(ua.encode()).hexdigest()[:12]}"

        async with _lock:
            _reap_locked()
            if len(PS) >= MAX_SESS:
                raise HTTPException(503, "עומס — נסו שוב בעוד רגע")
            open_now = _dev_count.get(dev, 0)
            if open_now >= MAX_PER_DEV:
                # הורגים את הישן ביותר של אותו מכשיר במקום לדחות: צופה
                # שסוגר טאב בלי ‎/px/close‎ לא אמור להיחסם מהסרט הבא.
                olds = sorted((p for p, s in PS.items() if s["dev"] == dev),
                              key=lambda p: PS[p]["t0"])
                while olds and _dev_count.get(dev, 0) >= MAX_PER_DEV:
                    _kill_locked(olds.pop(0), "concurrency")

            ps = secrets.token_urlsafe(18)
            url_key = secrets.token_bytes(32)
            mkey = b""
            if zs and CFG.get("encrypt"):
                try:
                    mkey = _media_key(bytes.fromhex(zs["k"]), ps)
                except Exception as e:
                    log.warning("zv_guard: גזירת מפתח נכשלה (%s) — בלי הצפנה", e)
            PS[ps] = {
                "chat": req.chat, "msg": req.msg, "route": req.route,
                "exp": req.exp, "sig": req.sig,
                "dev": dev, "sid": sid, "plat": plat, "ip": ip,
                "ua_h": hashlib.sha256(ua.encode()).hexdigest()[:16],
                "t0": time.time(), "last": time.time(), "expires": time.time() + TTL,
                "url_key": url_key, "mkey": mkey,
                "names": {}, "count": 0, "served": 0, "bytes": 0,
                "pos": 0.0, "seg_dur": SEG_DUR, "strikes": 0, "dead": None,
            }
            _dev_count[dev] = _dev_count.get(dev, 0) + 1
        STATS["open"] += 1
        return {
            "ps": ps,
            "url": f"/px/{ps}/i.m3u8",
            "enc": "zvx-ctr-v1" if mkey else "none",
            "win": WINDOW,
            "mode": mode,
        }

    # ── מניפסט ──────────────────────────────────────────────────────────
    @api.get("/px/{ps}/i.m3u8")
    async def px_manifest(ps: str, request: Request):
        s = _live(ps, request)
        up = await _fetch_upstream_manifest(s, await _client(), stream_sig)
        lines, n, dur = _rewrite(up, ps, s)
        async with _lock:
            s["count"] = n
            s["seg_dur"] = dur or SEG_DUR
        if CFG.get("watermark"):
            # מזהה הסשן בתוך הקובץ עצמו. אם מניפסט מודלף מופיע בפורום,
            # אפשר לדעת איזה סשן (ולכן איזה מכשיר) הוציא אותו.
            lines.insert(1, f"## zvx:{ps}")
        return Response("\n".join(lines) + "\n",
                        media_type="application/vnd.apple.mpegurl",
                        headers=_nostore())

    # ── מקטע ────────────────────────────────────────────────────────────
    @api.get("/px/{ps}/{name}")
    async def px_segment(ps: str, name: str, request: Request):
        s = _live(ps, request)
        ent = s["names"].get(name)
        if ent is None:
            _strike(ps, s, "unknown_seg")
            raise HTTPException(404, "not found")
        idx, upname = ent          # idx=-1 → מקטע האתחול (init), תמיד מותר

        now = time.time()
        # — חלון זוחל: שעון-קיר או המיקום המדווח, מה שגדול מביניהם.
        dur = s["seg_dur"] or SEG_DUR
        wall = (now - s["t0"]) / dur
        beat = s["pos"] / dur
        if idx >= 0 and idx > max(wall, beat) + WINDOW:
            _strike(ps, s, "ahead_of_window")
            raise HTTPException(403, "מחוץ לחלון הניגון")
        # — תקרת קצב: ממוצע מקטעים לשנייה מאז פתיחת הסשן.
        elapsed = max(1.0, now - s["t0"])
        if s["served"] > 8 and s["served"] / elapsed > RATE / dur:
            _strike(ps, s, "too_fast")
            raise HTTPException(429, "קצב גבוה מדי")
        # — תקרת סך-הכל: אי אפשר למשוך את אותו קובץ פעמיים בסשן אחד.
        if s["count"] and s["served"] > s["count"] * OVER:
            _strike(ps, s, "over_quota")
            raise HTTPException(403, "מכסת הסשן נוצלה")

        data, ctype = await _fetch_upstream_segment(s, upname, await _client(), stream_sig)
        if s["mkey"]:
            data = _ctr_encrypt(s["mkey"], _seg_iv(s["mkey"], name), data)
        async with _lock:
            s["served"] += 1
            s["bytes"] += len(data)
            s["last"] = now
        STATS["seg"] += 1
        return Response(content=data, media_type=ctype, headers=_nostore())

    # ── דופק / סגירה ────────────────────────────────────────────────────
    class BeatReq(BaseModel):
        ps: str
        t: float = 0.0

    @api.post("/px/beat")
    async def px_beat(req: BeatReq, request: Request):
        s = _live(req.ps, request)
        async with _lock:
            # רק קדימה, ורק עד סוף הפריט: דיווח מנופח לא פותח את החלון.
            cap = (s["count"] or 0) * (s["seg_dur"] or SEG_DUR) + 60
            s["pos"] = max(s["pos"], min(max(0.0, req.t), cap))
            s["last"] = time.time()
        return {"ok": True}

    @api.post("/px/close")
    async def px_close(req: BeatReq, request: Request):
        async with _lock:
            if req.ps in PS:
                _kill_locked(req.ps, "closed")
        return {"ok": True}

    # ── פאנל ────────────────────────────────────────────────────────────
    class AdminReq(BaseModel):
        password: str = ""
        mode: Optional[dict] = None
        encrypt: Optional[bool] = None
        block_ripper_ua: Optional[bool] = None
        require_origin: Optional[bool] = None
        watermark: Optional[bool] = None

    @api.post("/admin/guard")
    async def admin_guard(req: AdminReq, request: Request):
        check_panel_password(request, req.password)
        changed = False
        if isinstance(req.mode, dict):
            for p, v in req.mode.items():
                if p in PLATS and v in ("off", "monitor", "enforce"):
                    CFG["mode"][p] = v
                    changed = True
        for f in ("encrypt", "block_ripper_ua", "require_origin", "watermark"):
            v = getattr(req, f)
            if v is not None:
                CFG[f] = bool(v)
                changed = True
        if changed:
            _save_cfg()
        return {"ok": True, "cfg": CFG, "stats": _stats()}

    @api.get("/guard/stats")
    async def guard_stats(request: Request):
        if not is_local_request(request):
            raise HTTPException(404, "not found")
        return _stats()

    # ── חסימת הנתיבים הישירים ───────────────────────────────────────────
    # ‎/content‎ ממשיך להחזיר קישורים חתומים (האפליקציה והנגן הישיר תלויים
    # בהם), אבל ב-enforce הם כבר לא מספיקים: בלי סשן ניגון הם 403. כלומר
    # "להעתיק קישור מה-Network tab" מפסיק לעבוד, בלי לשנות את הקטלוג.
    api.add_middleware(_GuardMiddleware, is_local=is_local_request)

    log.info("zv_guard: הותקן. מצב=%s הצפנה=%s", CFG.get("mode"), CFG.get("encrypt"))
    return True


# ── לוגיקה פנימית ───────────────────────────────────────────────────────────
def _nostore():
    return {
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
        # בכוונה **בלי** ‎Access-Control-Allow-Origin: *‎. המניפסט הזה שייך
        # לסשן אחד באתר אחד; פתיחה לכל מקור היא בדיוק ההטמעה שאנחנו חוסמים.
        "Access-Control-Allow-Origin": os.environ.get("ZVX_ORIGIN", "null"),
        "Access-Control-Allow-Headers": "X-ZV-S, X-ZV-T, X-ZV-N, X-ZV-Sig, Range",
    }


def _stats():
    return {"cfg": CFG, "sessions": len(PS), "devices": len(_dev_count), **STATS}


def _live(ps: str, request: Request) -> dict:
    """מאתר סשן חי ומוודא שהוא עדיין שייך לאותו לקוח."""
    s = PS.get(ps)
    if not s:
        _deny("no_session")
        raise HTTPException(401, "סשן הניגון פג — רעננו את הדף")
    if s.get("dead"):
        _deny("dead")
        raise HTTPException(403, f"הסשן נסגר ({s['dead']})")
    if s["expires"] < time.time():
        _deny("expired")
        raise HTTPException(401, "סשן הניגון פג")
    ua = (request.headers.get("user-agent") or "")[:120]
    if hashlib.sha256(ua.encode()).hexdigest()[:16] != s["ua_h"]:
        # אותו ‎ps‎ מדפדפן אחר = הכתובת הודלפה. זו הסיבה המרכזית שהמניפסט
        # לכל סשן: כאן זה נתפס.
        _strike(ps, s, "ua_mismatch")
        raise HTTPException(403, "הסשן אינו שייך ללקוח הזה")
    return s


def _strike(ps: str, s: dict, why: str):
    _deny(why)
    s["strikes"] = s.get("strikes", 0) + 1
    log.warning("zv_guard: %s ps=%s dev=%s (%d/%d)", why, ps, s.get("dev"),
                s["strikes"], STRIKES)
    if s["strikes"] >= STRIKES:
        s["dead"] = why
        STATS["killed"] += 1


def _kill_locked(ps: str, why: str):
    s = PS.pop(ps, None)
    if not s:
        return
    dev = s["dev"]
    n = _dev_count.get(dev, 1) - 1
    if n > 0:
        _dev_count[dev] = n
    else:
        _dev_count.pop(dev, None)


def _reap_locked():
    now = time.time()
    for ps in [p for p, s in PS.items()
               if s["expires"] < now or (s.get("dead") and now - s["last"] > 300)
               or now - s["last"] > 1800]:
        _kill_locked(ps, "reaped")


def _upstream_q(s: dict, stream_sig) -> str:
    """חתימה פנימית טרייה. החתימה שהלקוח הביא עשויה לפוג באמצע סרט ארוך,
    ולכן השרת חותם לעצמו מחדש ולא נשען עליה."""
    exp = int(time.time()) + 3600
    sig = stream_sig(str(s["chat"]), str(s["msg"]), exp)
    return f"?exp={exp}&sig={sig}"


async def _fetch_upstream_manifest(s: dict, cli: httpx.AsyncClient, stream_sig) -> str:
    path = f"/{s['route']}/{s['chat']}/{s['msg']}/index.m3u8{_upstream_q(s, stream_sig)}"
    r = await cli.get(path)
    if r.status_code != 200:
        raise HTTPException(r.status_code if r.status_code in (403, 415, 503, 504) else 502,
                            f"המקור לא החזיר מניפסט ({r.status_code})")
    return r.text


async def _fetch_upstream_segment(s: dict, upname: str, cli: httpx.AsyncClient, stream_sig):
    path = f"/{s['route']}/{s['chat']}/{s['msg']}/{upname}{_upstream_q(s, stream_sig)}"
    r = await cli.get(path)
    if r.status_code != 200:
        raise HTTPException(502 if r.status_code >= 500 else r.status_code,
                            f"המקור לא החזיר מקטע ({r.status_code})")
    return r.content, r.headers.get("content-type", "video/mp2t")


def _rewrite(text: str, ps: str, s: dict):
    """מחליף כל כתובת מקטע בשם אטום, ומוחק פרמטרים של חתימה.

    הפלייליסט מגיע מ-‎/vh‎ (‎s0.ts‎) או מ-‎/vt‎ (‎/vt/<chat>/<msg>/s0.m4s‎
    עם ‎EXT-X-MAP‎), ולכן מזהים גם שם יחסי וגם נתיב מלא."""
    url_key = s["url_key"]
    names, out, i = {}, [], 0
    longest = 0.0
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXT-X-MAP:"):
            m = re.search(r'URI="([^"]+)"', line)
            if m:
                n = _seg_name(url_key, -1)
                names[n] = (-1, _basename(m.group(1)))
                out.append(f'#EXT-X-MAP:URI="/px/{ps}/{n}"')
                continue
            out.append(raw)
        elif line.startswith("#EXTINF:"):
            try:
                longest = max(longest, float(line[8:].split(",")[0]))
            except ValueError:
                pass
            out.append(raw)
        elif line and not line.startswith("#"):
            n = _seg_name(url_key, i)
            names[n] = (i, _basename(line))
            out.append(f"/px/{ps}/{n}")
            i += 1
        else:
            out.append(raw)
    s["names"] = names
    return out, i, (longest or SEG_DUR)


def _basename(u: str) -> str:
    return u.split("?")[0].rstrip("/").split("/")[-1]


# ── middleware ──────────────────────────────────────────────────────────────
class _GuardMiddleware:
    """חוסם גישה ישירה למדיה, וגם כלי-העתקה לפי UA.

    ASGI נקי ולא ‎BaseHTTPMiddleware‎: האחרון עוטף את הגוף ב-StreamingResponse
    ושובר בקשות Range על קבצים גדולים — בדיוק מה שהנגן עושה כל הזמן."""

    def __init__(self, app, is_local=None):
        self.app = app
        self.is_local = is_local

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        m = DIRECT_RE.match(path)
        if not m:
            return await self.app(scope, receive, send)

        h = {k.decode("latin-1").lower(): v.decode("latin-1")
             for k, v in scope.get("headers", [])}
        # בקשה פנימית של השרת לעצמו (‎/px‎ מושך את המקטע) — תמיד עוברת.
        if not h.get("x-forwarded-for") and not h.get("x-real-ip"):
            client = scope.get("client")
            if client and client[0] in ("127.0.0.1", "::1"):
                return await self.app(scope, receive, send)

        ua = h.get("user-agent", "")
        plat = _plat_hint(h)
        mode = mode_for(plat)
        if mode == "off":
            return await self.app(scope, receive, send)

        why = None
        if CFG.get("block_ripper_ua") and RIPPER_UA.search(ua):
            why = "ripper_ua"
        elif CFG.get("require_origin") and plat == "web":
            # דפדפן אמיתי שמנגן מדיה שולח ‎Sec-Fetch-Dest: video|audio|empty‎.
            # yt-dlp ו-IDM לא שולחים ‎Sec-Fetch-*‎ בכלל.
            if not h.get("sec-fetch-mode") and not h.get("origin") and not h.get("referer"):
                why = "no_browser_headers"
        if why:
            _deny(why)
            STATS["blocked_direct"] += 1
            log.warning("zv_guard: חסימת %s על %s ua=%r", why, path, ua[:80])
            if mode == "enforce":
                return await _plain(send, 403, "אין גישה ישירה למדיה")
        return await self.app(scope, receive, send)


async def _plain(send, status: int, msg: str):
    body = json.dumps({"detail": msg}, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"),
                            (b"cache-control", b"no-store"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})
