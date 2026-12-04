#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_live_gate — שידורים חיים מוסתרים כברירת מחדל, ומופעלים ערוץ-ערוץ מהפאנל.

  · ערוץ חי (is_live / קטגוריה "שידורים חיים") מופיע בקטלוג הציבורי (/content/lite,
    /content/live, /content/item) רק אם live_enabled == true. ברירת מחדל: כבוי.
  · /content המלא (שהפאנל טוען ושומר) לא מסונן — אחרת שמירה מהפאנל הייתה מוחקת
    ערוצים מוסתרים. שום ערוץ ושום הגדרה לא נמחקים.
  · POST /admin/live-probe {password,url} — בדיקה מהשרת אם השידור עונה.
  · LIVE_GATE=0 מכבה את הסינון (כל הערוצים חוזרים להופיע).
    python3 fix_live_gate.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_live_gate]"

A1 = '''_LITE_DROP = ("description", "cast")'''
N1 = A1 + '''
# [fix_live_gate] שידור חי מוצג לציבור רק אחרי הפעלה ידנית בפאנל
LIVE_GATE = os.environ.get("LIVE_GATE", "1") not in ("0", "false", "no")

def _live_hidden(e) -> bool:
    if not LIVE_GATE or not isinstance(e, dict):
        return False
    is_live = e.get("is_live") is True or e.get("category") == "שידורים חיים"
    return is_live and e.get("live_enabled") is not True'''

A2 = '''    for e in _expand_urls(load_content()):
        d = {k: v for k, v in e.items() if k not in _LITE_DROP}'''
N2 = '''    for e in _expand_urls(load_content()):
        if _live_hidden(e):                       # [fix_live_gate]
            continue
        d = {k: v for k, v in e.items() if k not in _LITE_DROP}'''

A3 = '''    e = (await _items_by_id_async(get_content_version())).get(item_id)
    if e is None:
        raise HTTPException(404, "not found")'''
N3 = '''    e = (await _items_by_id_async(get_content_version())).get(item_id)
    if e is None or _live_hidden(e):              # [fix_live_gate]
        raise HTTPException(404, "not found")'''

TAIL = '''# [fix_live_gate] בדיקת שידור מהשרת (לפאנל)
class _LiveProbeReq(BaseModel):
    password: str
    url: str

@api.post("/admin/live-probe")
async def _admin_live_probe(req: _LiveProbeReq, request: Request):
    check_panel_password(request, req.password)
    u = (req.url or "").strip()
    if u.startswith("/"):
        u = "http://127.0.0.1:8000" + u
    u = re.sub(r"^https?://zovex\\.duckdns\\.org", "http://127.0.0.1:8000", u)
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.hostname:
        return {"ok": False, "detail": "קישור לא תקין"}
    if p.hostname not in ("127.0.0.1", "localhost") and "_host_is_public" in globals() and not _host_is_public(p.hostname):
        return {"ok": False, "detail": "כתובת פנימית — לא נבדקת"}
    t0 = time.time()
    try:
        async with httpx.AsyncClient(timeout=9, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0"}) as cli:
            async with cli.stream("GET", u) as r:
                head = b""
                async for chunk in r.aiter_bytes():
                    head += chunk
                    if len(head) >= 4096:
                        break
        ms = int((time.time() - t0) * 1000)
        ct = (r.headers.get("content-type") or "").lower()
        hls = head.lstrip().startswith(b"#EXTM3U")
        playlist = "mpegurl" in ct or ".m3u8" in u.lower()
        # רשימת HLS חייבת להתחיל ב-#EXTM3U (דף שגיאה עם סיומת m3u8 אינו "עובד");
        # זרם TS ישיר מתחיל בבייט הסנכרון 0x47
        ok = r.status_code < 400 and (hls if playlist else (hls or "video" in ct or "octet-stream" in ct or head[:1] == b"\\x47"))
        kind = "HLS" if hls else (ct.split(";")[0] or "?")
        return {"ok": bool(ok), "status": r.status_code, "kind": kind, "ms": ms,
                "detail": ("עובד" if ok else f"לא תקין (HTTP {r.status_code}, {kind})")}
    except Exception as e:
        return {"ok": False, "detail": f"לא עונה: {type(e).__name__}"[:120]}'''

def _tail_insert(src, block):
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    if m: return src[:m.start()] + block + "\n\n" + src[m.start():]
    return src.rstrip("\n") + "\n\n" + block + "\n"

EDITS = [("הגדרת שער", A1, N1), ("סינון קטלוג", A2, N2), ("פריט בודד", A3, N3)]

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src.replace("\n\n" + TAIL + "\n", "\n", 1).replace(TAIL, "", 1)
        for _, a, n in EDITS: out = out.replace(n, a, 1)
        compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_livegate"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("check_panel_password", "urlparse", "import httpx", "BaseModel"):
        assert need in src, f"חסר {need}"
    out = src
    for nm, a, n in EDITS:
        c = out.count(a); assert c == 1, f"עוגן '{nm}': נמצא {c} פעמים"
        out = out.replace(a, n, 1)
    out = _tail_insert(out, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_livegate"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_livegate"); return 0
if __name__ == "__main__": sys.exit(main())
