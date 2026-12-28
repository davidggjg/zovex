# -*- coding: utf-8 -*-
"""zv_apk — המראה של ה-APK לעולם לא מגישה קובץ ישן מהגרסה האחרונה.

התקרית: נשמר latest=min=1.0.107, אבל /app/apk המשיך להגיש את הקובץ הישן.
שתי סיבות: (1) רענון כפוי רץ רק כשמחרוזת הקישור משתנה, והקישור
(…/releases/latest/…) לעולם לא משתנה; (2) הקו מהשרת לגיטהאב איטי (נמדד
~45KB/ש, 64MB ≈ 25 דקות) וההורדה המקורית נקטעת אחרי 180 שניות — בשקט.
התוצאה: עדכון כפוי → הורדת הקובץ הישן → שוב עדכון כפוי.

מה המודול עושה (נטען מ-main.py: ‎zv_apk.install(globals())‎):
  1. הגרסה נקראת **מתוך הקובץ עצמו** (versionName ב-AndroidManifest), לא
     מניחוש. ליד המטמון: zovex-latest.json
     {size, mtime_ns, sha256, source_url, downloaded_at, for_version}.
  2. ‎/app/apk‎ מגיש רק כשגרסת הקובץ ≥ latest. אחרת: 503 מיד (לא חוסם
     את המשתמש) ומתחילה הורדה ברקע.
  3. הורדה משלו, ברקע, אחת בכל פעם, בלי תקרת 3 דקות, עם התקדמות לפאנל.
  4. ‎/app/version/set‎: שינוי latest מפעיל הורדה (לא רק שינוי קישור), ואסור
     להעלות את min מעל גרסת הקובץ שבשרת (409).
  5. ‎/app/version‎ מחזיר ‎size‎ כשהקובץ תואם; ‎HEAD /app/apk‎ עובד.
  6. ‎GET /zovex-<גרסה>.apk‎ — קישור ציבורי לשיתוף (אותו קובץ). גרסה אחרת
     בקישור מפנה לגרסה שבשרת.
  7. ‎POST /app/apk/state‎ {password} — מצב מלא לפאנל.
  קובץ שהועלה ידנית (/panel/apk-upload) מזוהה אוטומטית לפי הגרסה שבתוכו.
לא נוגע ב: הדריסה של url/apk ב-/app/version, השומר ב-_apk_source_url,
source_url, /feedback, zv-auth.
"""
import asyncio
import hashlib
import json
import re
import struct
import time
import zipfile

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse

DL_MAX_SECONDS = 50 * 60
_ST = {"downloading": False, "error": "", "note": "", "started": 0.0, "finished": 0.0,
       "got": 0, "total": 0, "version": ""}


def _vt(s):
    try:
        return tuple(int(x) for x in str(s).strip().split("."))
    except Exception:
        return (0,)


def apk_version(path) -> str:
    try:
        with zipfile.ZipFile(path) as z:
            man = z.read("AndroidManifest.xml")
    except Exception:
        return ""
    try:
        v = _axml_version(man)
        if v: return v
    except Exception:
        pass
    hits = re.findall(r"(?<![\d.])\d+\.\d+\.\d+(?![\d.])", man.decode("utf-16-le", "ignore"))
    return hits[0] if hits else ""

def _axml_version(b: bytes) -> str:
    u16 = lambda o: struct.unpack_from("<H", b, o)[0]
    u32 = lambda o: struct.unpack_from("<I", b, o)[0]
    if u16(0) != 0x0003: return ""
    off = u16(2); strings = []
    while off + 8 <= len(b):
        typ, hsz, size = u16(off), u16(off + 2), u32(off + 4)
        if size < 8: break
        if typ == 0x0001:
            cnt, flags, sstart = u32(off + 8), u32(off + 16), u32(off + 20)
            utf8 = bool(flags & 0x100)
            for i in range(cnt):
                p = off + sstart + u32(off + hsz + i * 4)
                if utf8:
                    n = b[p]; p += 2 if n & 0x80 else 1
                    n = b[p]; 
                    if n & 0x80: n = ((n & 0x7F) << 8) | b[p + 1]; p += 2
                    else: p += 1
                    strings.append(b[p:p + n].decode("utf-8", "replace"))
                else:
                    n = u16(p); p += 2
                    if n & 0x8000: n = ((n & 0x7FFF) << 16) | u16(p); p += 2
                    strings.append(b[p:p + n * 2].decode("utf-16-le", "replace"))
        elif typ == 0x0102:
            ext = off + 16
            name = u32(ext + 4)
            if 0 <= name < len(strings) and strings[name] == "manifest":
                astart, asz, acnt = u16(ext + 8), u16(ext + 10), u16(ext + 12)
                for i in range(acnt):
                    a = ext + astart + i * asz
                    an, raw, dtype, data = u32(a + 4), u32(a + 8), b[a + 15], u32(a + 16)
                    if 0 <= an < len(strings) and strings[an] == "versionName":
                        if raw != 0xFFFFFFFF and raw < len(strings): return strings[raw]
                        if dtype == 0x03 and data < len(strings): return strings[data]
                return ""
        off += size
    return ""


def install(ns: dict):
    api = ns["api"]
    log = ns["log"]
    httpx = ns["httpx"]
    CACHE = ns["APK_CACHE_FILE"]
    META = CACHE.with_name("zovex-latest.json")
    load_ver = ns["load_app_version"]
    check_pw = ns["check_panel_password"]
    base = ns.get("STREAM_PUBLIC_BASE", "")
    if getattr(ns.get("_refresh_apk_cache"), "_zv_apk", False):
        return
    task = [None]

    def latest():
        try:
            return (load_ver().get("latest") or "").strip()
        except Exception:
            return ""

    def read_meta():
        try:
            return json.loads(META.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def write_meta(m):
        tmp = META.with_suffix(".tmp")
        tmp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        tmp.replace(META)

    def valid_file():
        return CACHE.exists() and CACHE.stat().st_size > 1_000_000

    def file_version():
        """גרסת הקובץ שבמטמון. מחושבת מחדש רק כשהקובץ השתנה (גודל/זמן)."""
        if not valid_file():
            return ""
        st = CACHE.stat()
        m = read_meta()
        if m.get("size") == st.st_size and m.get("mtime_ns") == st.st_mtime_ns and "for_version" in m:
            return m.get("for_version") or ""
        v = apk_version(CACHE)
        write_meta({"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": "",
                    "source_url": m.get("source_url", "") if m.get("size") == st.st_size else "(הועלה/הוחלף ידנית)",
                    "downloaded_at": int(st.st_mtime), "for_version": v})
        return v

    def matches():
        lt, fv = latest(), file_version()
        return bool(lt and fv) and _vt(fv) >= _vt(lt)

    def source():
        f = ns.get("_apk_source_url")
        try:
            return f() if f else ns.get("APK_SOURCE_URL", "")
        except Exception:
            return ns.get("APK_SOURCE_URL", "")

    def _last(**kw):
        d = ns.get("_apk_last")
        if isinstance(d, dict):
            d.update(ts=time.time(), **kw)

    async def _download():
        src = source()
        part = CACHE.with_suffix(".zvpart")
        _ST.update(downloading=True, error="", note="", started=time.time(), got=0, total=0, version="")
        try:
            log.info("APK: מוריד מ-%s", src)
            to = httpx.Timeout(connect=20.0, read=90.0, write=30.0, pool=20.0)
            async with httpx.AsyncClient(follow_redirects=True, timeout=to) as cli:
                async with cli.stream("GET", src) as r:
                    if r.status_code != 200:
                        raise RuntimeError(f"המקור החזיר HTTP {r.status_code}")
                    _ST["total"] = int(r.headers.get("content-length") or 0)
                    with part.open("wb") as f:
                        async for chunk in r.aiter_bytes(256 * 1024):
                            f.write(chunk)
                            _ST["got"] += len(chunk)
                            if time.time() - _ST["started"] > DL_MAX_SECONDS:
                                raise RuntimeError("ההורדה ארכה יותר מ-50 דקות — השתמש בהעלאה מהמחשב")
            if _ST["total"] and _ST["got"] != _ST["total"]:
                raise RuntimeError(f"ההורדה נקטעה ({_ST['got']} מתוך {_ST['total']} בתים)")
            if part.stat().st_size < 1_000_000:
                raise RuntimeError("קובץ קטן מדי — הקישור לא מוביל ל-APK")
            with part.open("rb") as f:
                if f.read(4) != b"PK\x03\x04":
                    raise RuntimeError("מה שירד אינו APK (כנראה דף אינטרנט) — בדוק את הקישור")
            v = await asyncio.to_thread(apk_version, part)
            if not v:
                raise RuntimeError("לא נמצאה גרסה בתוך הקובץ — אינו APK תקין")
            _ST["version"] = v
            _last(ok=True, error="", src=src, size=part.stat().st_size)
            cur = file_version()
            if cur and _vt(v) < _vt(cur):
                part.unlink(missing_ok=True)
                raise RuntimeError(f"בקישור יש גרסה ישנה יותר ({v}) מזו שבשרת ({cur}) — לא הוחלף")
            h = hashlib.sha256()
            with part.open("rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
            part.replace(CACHE)
            pin = ns.get("APK_PIN_FILE")
            if pin is not None:
                try:
                    pin.unlink(missing_ok=True)
                except Exception:
                    pass
            st = CACHE.stat()
            write_meta({"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": h.hexdigest(),
                        "source_url": src, "downloaded_at": int(time.time()), "for_version": v})
            lt = latest()
            if lt and _vt(v) < _vt(lt):
                _ST["error"] = (f"בקישור עדיין גרסה {v}, לא {lt} — כנראה הגרסה החדשה עוד לא פורסמה. "
                                f"עד שתפורסם, ‎/app/apk‎ מחזיר 503 (לא קובץ ישן).")
            log.info("✅ APK במטמון: גרסה %s (%.1f MB)", v, st.st_size / 1e6)
        except Exception as e:
            part.unlink(missing_ok=True)
            _ST["error"] = str(e)[:300] or e.__class__.__name__
            if not _ST["version"]:
                _last(ok=False, error=_ST["error"], src=src)
            log.warning("APK: הורדה נכשלה: %s", _ST["error"])
        finally:
            _ST.update(downloading=False, finished=time.time())

    def start_download(user_triggered=False) -> bool:
        if task[0] is not None and not task[0].done():
            return False
        # בקשה של משתמש אחרי כישלון טרי: לא לנסות מחדש בכל בקשה (רק פאנל/שמירה)
        if not user_triggered and _ST["error"] and time.time() - _ST["finished"] < 300:
            return False
        task[0] = asyncio.create_task(_download())
        return True

    async def refresh(force: bool = False) -> bool:
        """מחליף את ‎_refresh_apk_cache‎. לא חוסם: מתחיל הורדה ברקע אם צריך."""
        if matches() and not force:
            return True
        if not matches():
            start_download(user_triggered=force)
        return matches()

    refresh._zv_apk = True
    ns["_refresh_apk_cache"] = refresh

    # ── החלפת נתיב קיים באותו מקום בטבלה ─────────────────────────────────
    def replace_route(path, method, make):
        routes = api.router.routes
        for i, r in enumerate(routes):
            if getattr(r, "path", None) == path and method in (getattr(r, "methods", None) or set()):
                api.add_api_route(path, make(r.endpoint), methods=[method], include_in_schema=False)
                routes.insert(i, routes.pop())
                routes.pop(i + 1)
                return True
        log.warning("zv_apk: לא נמצא %s %s", method, path)
        return False

    def ver_get(orig):
        async def app_version_get_zv():
            v = await orig()
            if matches():
                v["size"] = CACHE.stat().st_size
            return v
        return app_version_get_zv

    def ver_set(orig):
        async def app_version_set_zv(request: Request):
            try:
                body = await request.json()
            except Exception:
                raise HTTPException(status_code=400, detail="גוף בקשה לא תקין")
            Req = ns["AppVersionSetReq"]
            fields = getattr(Req, "model_fields", None) or Req.__fields__
            req = Req(**{k: body.get(k) for k in fields if k in body})
            check_pw(request, req.password)
            cur = load_ver()
            old_latest = (cur.get("latest") or "").strip()
            new_min = (req.min or "").strip()
            if new_min and _vt(new_min) > _vt(cur.get("min") or "0"):
                fv = file_version()
                if not fv or _vt(new_min) > _vt(fv):
                    raise HTTPException(status_code=409, detail=(
                        f"לא מעלים את הגרסה המינימלית ל-{new_min}: הקובץ שבשרת הוא "
                        f"{fv or 'לא קיים'}. אחרת כל המשתמשים ייכנסו ללולאת עדכון. "
                        f"שמור קודם רק את 'גרסה אחרונה', חכה ל-✓ ואז העלה את המינימלית."))
            res = await orig(req, request)
            new_latest = (load_ver().get("latest") or "").strip()
            started = False
            if new_latest != old_latest or not matches():
                started = start_download(user_triggered=True) or bool(_ST["downloading"])
            if isinstance(res, dict):
                res["apk_refresh_started"] = started
                return res
            return {"ok": True, "version": load_ver(), "apk_refresh_started": started}
        return app_version_set_zv

    def refresh_ep(orig):
        async def app_apk_refresh_zv(request: Request):
            try:
                body = await request.json()
            except Exception:
                body = {}
            check_pw(request, body.get("password") or "")
            prev = CACHE.stat().st_size if CACHE.exists() else 0
            if matches() and not body.get("force"):
                return {"ok": True, "started": False, "previous_size": prev, "up_to_date": True}
            started = start_download(user_triggered=True)
            return {"ok": True, "started": started or bool(_ST["downloading"]), "previous_size": prev}
        return app_apk_refresh_zv

    # ── הגשה ─────────────────────────────────────────────────────────────
    def _gen():
        with CACHE.open("rb") as f:
            for b in iter(lambda: f.read(256 * 1024), b""):
                yield b

    def _headers(name):
        return {"Content-Length": str(CACHE.stat().st_size),
                "Content-Disposition": f'attachment; filename="{name}"',
                "Cache-Control": "no-cache"}

    def _unavailable():
        start_download()
        return HTTPException(status_code=503, detail="קובץ העדכון של הגרסה החדשה עוד לא מוכן בשרת — נסה שוב בעוד כמה דקות")

    def apk_get(orig):
        async def app_apk_zv():
            if not matches():
                raise _unavailable()
            return StreamingResponse(_gen(), media_type="application/vnd.android.package-archive",
                                     headers=_headers("zovex.apk"))
        return app_apk_zv

    async def app_apk_head():
        if not matches():
            return Response(status_code=503, headers={"Cache-Control": "no-cache"})
        return Response(status_code=200, media_type="application/vnd.android.package-archive",
                        headers=_headers("zovex.apk"))

    async def public_apk(ver: str, request: Request):
        if not re.fullmatch(r"\d+(\.\d+){1,3}", ver or ""):
            raise HTTPException(status_code=404)
        if not matches():
            raise _unavailable()
        fv = file_version()
        if ver != fv:
            return RedirectResponse(f"/zovex-{fv}.apk", status_code=302)
        if request.method == "HEAD":
            return Response(status_code=200, media_type="application/vnd.android.package-archive",
                            headers=_headers(f"zovex-{fv}.apk"))
        return StreamingResponse(_gen(), media_type="application/vnd.android.package-archive",
                                 headers=_headers(f"zovex-{fv}.apk"))

    async def apk_state(request: Request):
        try:
            body = await request.json()
        except Exception:
            body = {}
        check_pw(request, body.get("password") or "")
        lt, fv, ok = latest(), file_version(), matches()
        ex = valid_file()
        m = read_meta()
        el = max(0.001, (time.time() if _ST["downloading"] else _ST["finished"]) - _ST["started"]) if _ST["started"] else 0
        speed = _ST["got"] / el if el else 0
        eta = int((_ST["total"] - _ST["got"]) / speed) if (_ST["downloading"] and speed > 0 and _ST["total"]) else None
        has_upload = any(getattr(r, "path", "") == "/panel/apk-upload" for r in api.router.routes)
        return JSONResponse({
            "latest": lt, "file_version": fv, "match": ok, "exists": ex,
            "size": CACHE.stat().st_size if ex else 0,
            "size_mb": round(CACHE.stat().st_size / 1e6, 1) if ex else 0,
            "updated": time.strftime("%H:%M · %d/%m", time.localtime(m.get("downloaded_at") or CACHE.stat().st_mtime)) if ex else "",
            "source_used": m.get("source_url", ""), "source": source(),
            "downloading": bool(_ST["downloading"]),
            "got_mb": round(_ST["got"] / 1e6, 1), "total_mb": round(_ST["total"] / 1e6, 1),
            "speed_kbps": int(speed / 1024), "eta_s": eta,
            "error": "" if _ST["downloading"] else _ST["error"],
            "public_url": f"{base}/zovex-{fv}.apk" if ok else "",
            "upload_page": "/panel/apk-upload" if has_upload else "",
        })

    replace_route("/app/version", "GET", ver_get)
    replace_route("/app/version/set", "POST", ver_set)
    replace_route("/app/apk", "GET", apk_get)
    replace_route("/app/apk/refresh", "POST", refresh_ep)
    api.add_api_route("/app/apk", app_apk_head, methods=["HEAD"], include_in_schema=False)
    api.add_api_route("/zovex-{ver}.apk", public_apk, methods=["GET", "HEAD"], include_in_schema=False)
    api.add_api_route("/app/apk/state", apk_state, methods=["POST"], include_in_schema=False)
    log.info("zv_apk: שומר גרסת APK פעיל")
