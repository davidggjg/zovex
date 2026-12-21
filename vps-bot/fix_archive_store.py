#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_archive_store — העלאת סרטונים נבחרים (תוכן AI שלך) ל-archive.org, ניגון דרך הקישור שלנו.

## איך זה עובד
  · בפאנל מחפשים סרט/פרק, מסמנים ולוחצים "העלה לארכיון".
  · השרת מוריד את הקובץ מטלגרם (דרך ‎/stream‎ המקומי, כל בריכת הבוטים), מעלה
    אותו ל-archive.org בממשק ה-S3 שלהם, ומוודא שהקובץ זמין להורדה.
  · מאותו רגע ‎/stream/<chat>/<msg>‎ של הפריט מושך מ-archive.org במקום מטלגרם.
    הקישור שהאתר והאפליקציה רואים **לא משתנה** — אותו קישור חתום שלנו, וכתובת
    archive.org לא מופיעה בשום מקום אצל הצופה. המשך צפייה, קפיצות (Range)
    והורדת כתוביות — כמו קודם, כי מבחינת הנגן זה אותו קישור.
  · archive.org לא עונה / קובץ חסר → נופלים אוטומטית לטלגרם, בלי שהצופה ירגיש.
  · המפתחות של archive.org נשמרים רק בשרת (DATA_DIR/archive_keys.json, 600),
    מוזנים מהפאנל ולעולם לא מוחזרים אליו.
  · "כבה" בפאנל מחזיר את הפריט לטלגרם (לא מוחק מ-archive.org).

API (סיסמת אדמין): /archive/keys · /archive/search · /archive/upload · /archive/status · /archive/off

    MAIN_PY=... python3 fix_archive_store.py [--check|--revert]
"""
import os, shutil, sys

PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[archive_store.2]"
OLD_MARKER = "[archive_store]"
ANCHOR = "# ── ניהול ערוצי אחסון (ריבוי ערוצים + גלישה)"
HOOK_OLD = ("    if chat_id < 0 and _stream_bots:\n"
            "        return await stream_from_channel(chat_id, message_id, request)\n")
HOOK_NEW = ("    _ar = _archive_lookup(chat_id, message_id)   # [archive_store]\n"
            "    if _ar:\n"
            "        _arr = await _archive_serve(_ar, request)\n"
            "        if _arr is not None:\n"
            "            return _arr\n" + HOOK_OLD)
STREAM_HEAD = "async def stream(chat_id: int, message_id: int, request: Request,"

BLOCK = r'''# ── [archive_store] סרטונים נבחרים ב-archive.org, מוגשים דרך הקישור שלנו ──────
# [archive_store.2] העלאה בחלקים במקביל · שימוש חוזר בקובץ שכבר הורד
ARCHIVE_FILE = DATA_DIR / "archive_store.json"
ARCHIVE_KEYS_FILE = DATA_DIR / "archive_keys.json"
ARCHIVE_TMP = Path(os.environ.get("ARCHIVE_TMP", str(DATA_DIR / "archive_tmp")))
ARCHIVE_S3 = "https://s3.us.archive.org"
ARCHIVE_DL = "https://archive.org/download"
_archive = {"items": {}}           # "chat:msg" → {id,title,identifier,file,url,status,…}
_archive_q = None
_archive_worker_task = None
_archive_client = None


def _archive_load():
    try:
        _archive["items"] = json.loads(ARCHIVE_FILE.read_text(encoding="utf-8")).get("items", {})
    except Exception:
        _archive["items"] = {}
    for it in _archive["items"].values():          # עבודה שנקטעה ב-restart
        if it.get("status") in ("ממתין", "מוריד", "מעלה"):
            it["status"] = "נקטע — לחץ שוב העלה"


def _archive_save():
    try:
        tmp = ARCHIVE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"items": _archive["items"]}, ensure_ascii=False))
        tmp.replace(ARCHIVE_FILE)
    except Exception as e:
        log.warning("archive: שמירה נכשלה: %s", e)


_archive_load()


def _archive_keys():
    try:
        k = json.loads(ARCHIVE_KEYS_FILE.read_text())
        if k.get("access") and k.get("secret"):
            return k["access"], k["secret"]
    except Exception:
        pass
    return None


def _archive_lookup(chat_id, message_id):
    it = _archive["items"].get(f"{chat_id}:{message_id}")
    return it if it and it.get("status") == "פעיל" and it.get("url") else None


def _archive_http():
    global _archive_client
    if _archive_client is None:
        _archive_client = httpx.AsyncClient(
            follow_redirects=True, headers={"User-Agent": "zovex-archive/1.0"},
            timeout=httpx.Timeout(20.0, read=60.0),
            limits=httpx.Limits(max_connections=300, max_keepalive_connections=50))
    return _archive_client


async def _archive_serve(it, request):
    """מעביר את הבקשה (כולל Range) ל-archive.org. כשל → None, ונופלים לטלגרם."""
    hdr = {}
    rng = request.headers.get("Range")
    if rng:
        hdr["Range"] = rng
    c = _archive_http()
    try:
        r = await c.send(c.build_request("GET", it["url"], headers=hdr), stream=True)
    except Exception as e:
        log.warning("archive: %s לא ענה (%s) — טלגרם", it.get("identifier"), type(e).__name__)
        return None
    if r.status_code not in (200, 206):
        await r.aclose()
        log.warning("archive: %s החזיר %s — טלגרם", it.get("identifier"), r.status_code)
        return None
    headers = {k: r.headers[k] for k in ("Content-Range", "Content-Length") if k in r.headers}
    headers["Accept-Ranges"] = "bytes"
    headers.update(CORS_MEDIA)

    async def body():
        try:
            async for ch in r.aiter_raw():
                yield ch
        finally:
            await r.aclose()
    return StreamingResponse(body(), status_code=r.status_code, headers=headers,
                             media_type=it.get("mime") or r.headers.get("Content-Type") or "video/mp4")


def _archive_item_ref(e):
    """(chat, msg) של פריט תוכן."""
    msg = e.get("channel_msg_id")
    chat = e.get("channel_id") or STREAM_CHANNEL_ID
    if not msg:
        m = re.search(r"/stream/(-?\d+)/(\d+)", str(e.get("video_url") or ""))
        if not m:
            return None
        chat, msg = int(m.group(1)), int(m.group(2))
    try:
        return int(chat), int(msg)
    except Exception:
        return None


def _archive_title(e):
    if e.get("series_name"):
        return f"{e['series_name']} ע{e.get('season_number') or 1} פ{e.get('episode_number') or '?'}"
    return str(e.get("title") or e.get("id") or "")


def _archive_ident(e, chat, msg):
    base = re.sub(r"[^a-z0-9]+", "-", str(e.get("id") or "").lower()).strip("-")[:60] or "item"
    h = hashlib.sha1(f"{chat}/{msg}".encode()).hexdigest()[:8]
    return f"zovex-ai-{base}-{h}"


ARCHIVE_PART = 32 << 20                 # [archive_store.2] חלק בהעלאה מקבילית
ARCHIVE_PAR = int(os.environ.get("ARCHIVE_PAR", "8"))


async def _archive_multipart(c, keys, it, tmpf, size, fname, meta):
    """[archive_store.2] העלאה בחלקים במקביל (S3 multipart). חיבור בודד ל-archive.org
    איטי מאוד; כמה חיבורים במקביל מכפילים את המהירות. כל כשל → False,
    והקורא עובר להעלאה הרגילה בחיבור אחד."""
    base = f"{ARCHIVE_S3}/{it['identifier']}/{fname}"
    auth = {"authorization": f"LOW {keys[0]}:{keys[1]}"}
    try:
        r = await c.post(base + "?uploads", headers={**auth, **meta, "Content-Type": it["mime"]},
                         timeout=httpx.Timeout(60.0, read=120.0))
        m = re.search(r"<UploadId>([^<]+)</UploadId>", r.text or "")
        if r.status_code not in (200, 201) or not m:
            log.warning("archive: multipart לא נתמך (%s) — חיבור אחד", r.status_code)
            return False
    except Exception as e:
        log.warning("archive: multipart init נכשל (%s) — חיבור אחד", type(e).__name__)
        return False
    uid = m.group(1)
    q_uid = quote(uid, safe="")
    n = (size + ARCHIVE_PART - 1) // ARCHIVE_PART
    etags = {}
    done = {"b": 0}
    sem = asyncio.Semaphore(max(1, ARCHIVE_PAR))

    async def one(i):
        async with sem:
            off = i * ARCHIVE_PART
            ln = min(ARCHIVE_PART, size - off)
            with open(tmpf, "rb") as f:
                f.seek(off)
                data = f.read(ln)
            for att in range(5):
                try:
                    rr = await c.put(f"{base}?partNumber={i + 1}&uploadId={q_uid}", content=data,
                                     headers={**auth, "Content-Length": str(ln)},
                                     timeout=httpx.Timeout(60.0, read=900.0, write=900.0))
                    if rr.status_code in (200, 201) and rr.headers.get("ETag"):
                        etags[i + 1] = rr.headers["ETag"]
                        done["b"] += ln
                        it["progress"] = int(done["b"] * 100 / max(1, size))
                        return
                    wait = 30 if rr.status_code == 503 else 5 * (att + 1)
                except Exception:
                    wait = 5 * (att + 1)
                await asyncio.sleep(wait)
            raise RuntimeError(f"חלק {i + 1} נכשל")

    try:
        await asyncio.gather(*(one(i) for i in range(n)))
        body = "<CompleteMultipartUpload>" + "".join(
            f"<Part><PartNumber>{k}</PartNumber><ETag>{etags[k]}</ETag></Part>"
            for k in sorted(etags)) + "</CompleteMultipartUpload>"
        r = await c.post(f"{base}?uploadId={q_uid}", content=body.encode(),
                         headers={**auth, "Content-Type": "application/xml"},
                         timeout=httpx.Timeout(60.0, read=1800.0))
        if r.status_code in (200, 201) and "<Error>" not in (r.text or ""):
            return True
        log.warning("archive: multipart complete החזיר %s: %s", r.status_code, (r.text or "")[:200])
    except Exception as e:
        log.warning("archive: multipart נכשל (%s) — חיבור אחד", e)
    try:
        await c.delete(f"{base}?uploadId={q_uid}", headers=auth)
    except Exception:
        pass
    return False


async def _archive_job(key):
    it = _archive["items"][key]
    keys = _archive_keys()
    if not keys:
        it.update(status="❌ חסרים מפתחות archive.org"); _archive_save(); return
    chat, msg = (int(x) for x in key.split(":"))
    ARCHIVE_TMP.mkdir(parents=True, exist_ok=True)
    tmpf = ARCHIVE_TMP / f"{chat}_{msg}.part"
    for old in ARCHIVE_TMP.glob("*.part"):           # [archive_store.2] שאריות של עבודות אחרות
        if old != tmpf:
            try:
                old.unlink()
            except Exception:
                pass
    try:
        # 1. הורדה מטלגרם דרך /stream המקומי (בריכת הבוטים, עם חתימה פנימית)
        it.update(status="מוריד", progress=0, error="")
        _archive_save()
        q = ""
        if SIGN_SECRET:
            iexp = int(time.time()) + SIGN_TTL
            q = f"?exp={iexp}&sig={_stream_sig(str(chat), str(msg), iexp)}"
        c = _archive_http()
        async with c.stream("GET", f"http://127.0.0.1:{PORT}/stream/{chat}/{msg}{q}",
                            timeout=httpx.Timeout(60.0, read=300.0)) as r:
            if r.status_code != 200:
                raise RuntimeError(f"הורדה מטלגרם החזירה {r.status_code}")
            size = int(r.headers.get("Content-Length") or 0)
            import shutil as _sh
            if size and _sh.disk_usage(str(ARCHIVE_TMP)).free < size * 1.2 + 2e9:
                raise RuntimeError("אין מספיק מקום בדיסק")
            it["mime"] = (r.headers.get("Content-Type") or "video/mp4").split(";")[0]
            got = 0
            if size and tmpf.exists() and tmpf.stat().st_size == size:
                got = size                            # [archive_store.2] כבר הורד בניסיון קודם
            else:
                with open(tmpf, "wb") as f:
                    async for ch in r.aiter_bytes(1 << 20):
                        f.write(ch)
                        got += len(ch)
                        if size:
                            it["progress"] = int(got * 100 / size)
        if size and got != size:
            raise RuntimeError(f"הורדה חלקית ({got}/{size})")
        size = got
        ext = {"video/mp4": "mp4", "video/x-matroska": "mkv", "video/webm": "webm",
               "video/quicktime": "mov"}.get(it["mime"], "mp4")
        fname = f"video.{ext}"
        # 2. העלאה ל-archive.org (S3)
        it.update(status="מעלה", progress=0, size=size, file=fname)
        _archive_save()
        title = it.get("title") or it["identifier"]

        async def feed():
            sent = 0
            with open(tmpf, "rb") as f:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        break
                    sent += len(b)
                    it["progress"] = int(sent * 100 / max(1, size))
                    yield b
        meta = {
            "x-amz-auto-make-bucket": "1",
            "x-archive-meta-mediatype": "movies",
            "x-archive-meta01-collection": "opensource_movies",
            "x-archive-meta-title": "uri(" + quote(title) + ")",
            "x-archive-meta-description": "uri(" + quote("AI-generated video") + ")",
            "x-archive-meta-subject": "AI-generated",
            "x-archive-size-hint": str(size),
            "x-archive-queue-derive": "0",
        }
        mp_ok = await _archive_multipart(c, keys, it, tmpf, size, fname, meta)
        hdrs = {
            "authorization": f"LOW {keys[0]}:{keys[1]}",
            "x-amz-auto-make-bucket": "1",
            "x-archive-meta-mediatype": "movies",
            "x-archive-meta01-collection": "opensource_movies",
            "x-archive-meta-title": "uri(" + quote(title) + ")",
            "x-archive-meta-description": "uri(" + quote("AI-generated video") + ")",
            "x-archive-meta-subject": "AI-generated",
            "x-archive-size-hint": str(size),
            "x-archive-queue-derive": "0",
            "Content-Length": str(size),
            "Content-Type": it["mime"],
        }
        if not mp_ok:
            it["progress"] = 0
            r = await c.put(f"{ARCHIVE_S3}/{it['identifier']}/{fname}", content=feed(), headers=hdrs,
                            timeout=httpx.Timeout(60.0, read=3600.0, write=3600.0))
            if r.status_code not in (200, 201):
                raise RuntimeError(f"archive.org החזיר {r.status_code}: {r.text[:200]}")
        it["url"] = f"{ARCHIVE_DL}/{it['identifier']}/{fname}"
        # 3. מוודאים שהקובץ באמת זמין לפני שמעבירים אליו צופים
        it.update(status="בודק זמינות", progress=100)
        _archive_save()
        for _ in range(90):                          # עד ~3 שעות
            try:
                rr = await c.get(it["url"], headers={"Range": "bytes=0-1"})
                if rr.status_code in (200, 206):
                    it.update(status="פעיל", t=int(time.time()))
                    log.info("archive: %s פעיל", it["identifier"])
                    break
            except Exception:
                pass
            await asyncio.sleep(120)
        else:
            it["status"] = "❌ הקובץ לא נהיה זמין — נסה שוב מאוחר יותר"
    except Exception as e:
        it.update(status="❌ שגיאה", error=f"{type(e).__name__}: {e}"[:300])
        log.warning("archive: %s נכשל — %s", key, e)
    finally:
        if not str(it.get("status", "")).startswith("❌"):   # בכשל — נשאר, לחיסכון בהורדה
            try:
                tmpf.unlink()
            except Exception:
                pass
        _archive_save()


async def _archive_worker():
    """אחד בכל פעם: קבצים גדולים, דיסק מוגבל."""
    while True:
        key = await _archive_q.get()
        try:
            await _archive_job(key)
        except Exception:
            log.exception("archive worker")


def _archive_enqueue(key):
    global _archive_q, _archive_worker_task
    if _archive_q is None:
        _archive_q = asyncio.Queue()
    if _archive_worker_task is None or _archive_worker_task.done():
        _archive_worker_task = asyncio.create_task(_archive_worker())
    _archive_q.put_nowait(key)


class ArchiveKeysReq(BaseModel):
    password: str
    access: str
    secret: str


class ArchiveSearchReq(BaseModel):
    password: str
    q: str = ""


class ArchiveIdsReq(BaseModel):
    password: str
    ids: list = []


class ArchiveOffReq(BaseModel):
    password: str
    key: str


@api.post("/archive/keys")
async def archive_keys(req: ArchiveKeysReq, request: Request):
    check_panel_password(request, req.password)
    a, s = req.access.strip(), req.secret.strip()
    if not a or not s:
        raise HTTPException(status_code=400, detail="חסר מפתח")
    ARCHIVE_KEYS_FILE.write_text(json.dumps({"access": a, "secret": s}))
    try:
        os.chmod(ARCHIVE_KEYS_FILE, 0o600)
    except Exception:
        pass
    return {"ok": True}


@api.post("/archive/search")
async def archive_search(req: ArchiveSearchReq, request: Request):
    check_panel_password(request, req.password)
    q = req.q.strip().lower()
    if len(q) < 2:
        return {"items": []}
    out = []
    for e in load_content():
        hay = " ".join(str(e.get(k) or "") for k in ("title", "series_name", "original_title", "id")).lower()
        if q not in hay:
            continue
        ref = _archive_item_ref(e)
        if not ref:
            continue
        a = _archive["items"].get(f"{ref[0]}:{ref[1]}") or {}
        out.append({"id": e.get("id"), "title": _archive_title(e), "status": a.get("status", "")})
        if len(out) >= 150:
            break
    out.sort(key=lambda x: x["title"])
    return {"items": out}


@api.post("/archive/upload")
async def archive_upload(req: ArchiveIdsReq, request: Request):
    check_panel_password(request, req.password)
    if not _archive_keys():
        raise HTTPException(status_code=400, detail="קודם הזן את מפתחות archive.org")
    want = {str(x) for x in (req.ids or [])}
    n = 0
    for e in load_content():
        if str(e.get("id")) not in want:
            continue
        ref = _archive_item_ref(e)
        if not ref:
            continue
        key = f"{ref[0]}:{ref[1]}"
        cur = _archive["items"].get(key) or {}
        if cur.get("status") in ("ממתין", "מוריד", "מעלה", "בודק זמינות", "פעיל"):
            continue
        _archive["items"][key] = {"id": e.get("id"), "title": _archive_title(e),
                                  "identifier": cur.get("identifier") or _archive_ident(e, *ref),
                                  "status": "ממתין", "progress": 0}
        _archive_enqueue(key)
        n += 1
    _archive_save()
    return {"ok": True, "queued": n}


@api.post("/archive/status")
async def archive_status(req: PoolPwReq, request: Request):
    check_panel_password(request, req.password)
    items = [{"key": k, **{x: v.get(x) for x in ("title", "status", "progress", "error", "identifier", "size")}}
             for k, v in _archive["items"].items()]
    items.sort(key=lambda x: (x["status"] != "פעיל", x["title"] or ""))
    return {"keys": bool(_archive_keys()), "items": items}


@api.post("/archive/off")
async def archive_off(req: ArchiveOffReq, request: Request):
    """מחזיר פריט לטלגרם (לא מוחק מ-archive.org)."""
    check_panel_password(request, req.password)
    it = _archive["items"].get(req.key)
    if not it:
        raise HTTPException(status_code=404, detail="לא נמצא")
    if it.get("status") in ("מוריד", "מעלה"):
        raise HTTPException(status_code=400, detail="באמצע העלאה — נסה אחרי שתסתיים")
    _archive["items"].pop(req.key, None)
    _archive_save()
    return {"ok": True}


'''


def func_span(src, header):
    s = src.index(header)
    import re
    m = re.compile(r"\n(?=(?:@api\.|async def |def |class )\S)").search(src, s + len(header))
    return s, (m.start() if m else len(src))


def apply(src):
    if MARKER in src:
        print("✓ כבר מותקן")
        return src
    if OLD_MARKER in src:                     # גרסה 1 מותקנת: מחליפים רק את הבלוק
        i = src.index("# ── [archive_store]")
        out = src[:i] + BLOCK + src[src.index(ANCHOR, i):]
        compile(out, "main.py", "exec")
        return out
    assert src.count(ANCHOR) == 1, "נקודת העיגון לא נמצאה (ניהול ערוצי אחסון)"
    for need in ("class PoolPwReq", "def check_panel_password", "def load_content",
                 "def _stream_sig", "SIGN_TTL", "CORS_MEDIA", "import httpx"):
        assert need in src, f"חסר ב-main.py: {need}"
    s, e = func_span(src, STREAM_HEAD)
    body = src[s:e]
    assert body.count(HOOK_OLD) == 1, "המסלול /stream שונה — לא נוגעים"
    out = src[:s] + body.replace(HOOK_OLD, HOOK_NEW) + src[e:]
    i = out.index(ANCHOR)
    out = out[:i] + BLOCK + out[i:]
    compile(out, "main.py", "exec")
    return out


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    bak = PATH + ".bak_archive"
    if arg == "--revert":
        if OLD_MARKER not in src:
            print("אין מה לשחזר"); return 0
        out = src.replace(HOOK_NEW, HOOK_OLD)
        i = out.index("# ── [archive_store]")
        out = out[:i] + out[out.index(ANCHOR, i):]
        open(PATH, "w", encoding="utf-8").write(out)
        print("✓ הוסר"); return 0
    out = apply(src)
    if arg == "--check":
        print("✓ בדיקה עברה — לא נכתב כלום"); return 0
    if MARKER in src:
        return 0
    shutil.copy2(PATH, bak)
    open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", bak); return 0


if __name__ == "__main__":
    sys.exit(main())
