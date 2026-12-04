#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fix_og_render — תצוגה מקדימה נכונה בשיתוף קישור לסרט/סדרה (וואטסאפ, טלגרם, פייסבוק...).

הבעיה: האפליקציה והאתר משתפים ‎/<slug>/watch‎ או ‎/watch?id=<id>‎. לכתובות האלה אין
עמוד SEO מוכן (רק ‎/<slug>/‎ קיים, וגם הוא רק לתוכן שהיה בזמן הפריסה), ולכן סורק
הקישורים קיבל את העמוד הכללי עם תמונת ZOVEX.

התיקון: GET /og-render — nginx מפנה לכאן *רק* סורקי תצוגה מקדימה (לפי User-Agent),
עם הכתובת המקורית בכותרת X-Orig-URI. כאן מזהים את הסרט/הסדרה/הפרק ומחזירים HTML
קטן עם og:title / og:description / og:image (הפוסטר) / og:url. משתמשים אמיתיים
וגוגל לא מגיעים לכאן בכלל. לא נמצא → העמוד הכללי של האתר, כמו היום.
    python3 fix_og_render.py [--check|--revert]   ·   אחרי: systemctl restart zovex-bot"""
import os, re, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[fix_og_render]"
TAIL = '''# [fix_og_render] HTML עם og לפי הכתובת — לסורקי תצוגה מקדימה בלבד (nginx מפנה)
OG_SITE = os.environ.get("OG_SITE_URL", "https://zovex.duckdns.org").rstrip("/")
OG_SITE_DIR = Path(os.environ.get("SITE_DIR", "/opt/zovex-site"))

def _og_find(path: str, query: str):
    from urllib.parse import unquote, parse_qs
    items = load_content()
    hidden = globals().get("_live_hidden") or (lambda e: False)
    items = [e for e in items if isinstance(e, dict) and not hidden(e)]
    qs = parse_qs(query or "")
    parts = [p for p in path.strip("/").split("/") if p]
    if parts and parts[0] == "watch" and qs.get("id"):
        want = qs["id"][0]
        e = next((x for x in items if str(x.get("id")) == want), None)
        return (e, None) if e else (None, None)
    if not parts or parts[0] in ("live", "search", "legal", "privacy", "app"):
        return None, None
    slug = parts[0]; ep = parts[1] if len(parts) > 1 and parts[1] != "watch" else None
    dec = unquote(slug)
    ser = next((x for x in items if x.get("series_name") and x.get("custom_slug") == slug), None) \\
        or next((x for x in items if x.get("series_name") == dec.replace("-", " ")), None)
    if ser:
        name = ser["series_name"]
        eps = [x for x in items if x.get("series_name") == name]
        if ep:
            d = unquote(ep)
            sm = re.search(r"(?:season|עונה)[^0-9]*(\\d+)", d, re.I)
            em = re.search(r"(?:episode|פרק)[^0-9]*(\\d+)", d, re.I) or re.search(r"(\\d+)$", d)
            sn, en = int(sm.group(1)) if sm else 1, int(em.group(1)) if em else None
            hit = next((x for x in eps if (x.get("season_number") or 1) == sn and str(x.get("episode_number")) == str(en)), None)
            if hit:
                return hit, name
        best = next((x for x in eps if x.get("thumbnail_url") and x.get("description")), None) \\
            or next((x for x in eps if x.get("thumbnail_url")), None) or eps[0]
        return {**best, "_series_only": True}, name
    mov = next((x for x in items if not x.get("series_name") and x.get("custom_slug") == slug), None)
    if mov:
        return mov, None
    tail = dec.split("-")[-1]
    if len(tail) >= 6:
        mov = next((x for x in items if str(x.get("id", "")).startswith(tail)), None)
        if mov:
            return mov, mov.get("series_name")
    return None, None

def _og_esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))

@api.get("/og-render", include_in_schema=False)
async def _og_render(request: Request):
    from urllib.parse import urlsplit
    raw = request.headers.get("x-orig-uri") or request.query_params.get("u") or "/"
    sp = urlsplit(raw)
    try:
        e, series = await asyncio.to_thread(_og_find, sp.path, sp.query)
    except Exception:
        e, series = None, None
    if not e:
        f = OG_SITE_DIR / "index.html"
        return HTMLResponse(f.read_text(encoding="utf-8") if f.exists() else "<html></html>")
    if series and not e.get("_series_only") and e.get("episode_number"):
        title = f"{series} · עונה {e.get('season_number') or 1} פרק {e.get('episode_number')}"
    else:
        title = series or e.get("title") or "ZOVEX"
    if e.get("year") and not series:
        title += f" ({e.get('year')})"
    desc = (e.get("description") or "").strip().replace("\\n", " ")
    desc = (desc[:200] + "…") if len(desc) > 200 else (desc or "צפייה ישירה ב-ZOVEX — חינם, בלי הרשמה.")
    img = e.get("thumbnail_url") or e.get("backdrop_url") or f"{OG_SITE}/og.jpg"
    if img.startswith("/"):
        img = OG_SITE + img
    url = OG_SITE + (sp.path or "/") + (("?" + sp.query) if sp.query else "")
    kind = "video.episode" if series and e.get("episode_number") and not e.get("_series_only") else ("video.tv_show" if series else "video.movie")
    t, d, i, u = _og_esc(title + " · ZOVEX"), _og_esc(desc), _og_esc(img), _og_esc(url)
    html = f"""<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<title>{t}</title><meta name="description" content="{d}">
<meta property="og:type" content="{kind}"><meta property="og:site_name" content="ZOVEX"><meta property="og:locale" content="he_IL">
<meta property="og:title" content="{t}"><meta property="og:description" content="{d}">
<meta property="og:image" content="{i}"><meta property="og:image:secure_url" content="{i}"><meta property="og:image:alt" content="{t}">
<meta property="og:url" content="{u}"><link rel="canonical" href="{u}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{t}">
<meta name="twitter:description" content="{d}"><meta name="twitter:image" content="{i}">
</head><body><h1>{t}</h1><p>{d}</p><img src="{i}" alt="{t}"><p><a href="{u}">צפייה ב-ZOVEX</a></p></body></html>"""
    return HTMLResponse(html, headers={"Cache-Control": "public, max-age=600"})'''

def _tail_insert(src, block):
    m = re.search(r"^if __name__ == [\"']__main__[\"']\s*:", src, re.M)
    if m: return src[:m.start()] + block + "\n\n" + src[m.start():]
    return src.rstrip("\n") + "\n\n" + block + "\n"

def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src: print("אין מה לשחזר"); return 0
        out = src.replace("\n\n" + TAIL + "\n", "\n", 1).replace(TAIL, "", 1); compile(out, "main.py", "exec")
        shutil.copy2(PATH, PATH + ".bak_ogrender"); open(PATH, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if MARKER in src: print("✓ כבר מותקן"); return 0
    for need in ("def load_content", "HTMLResponse", "import asyncio", "Path("):
        assert need in src, f"חסר {need}"
    out = _tail_insert(src, TAIL); compile(out, "main.py", "exec")
    if arg == "--check": print("✓ בדיקה עברה"); return 0
    shutil.copy2(PATH, PATH + ".bak_ogrender"); open(PATH, "w", encoding="utf-8").write(out)
    print("✓ הוחל. גיבוי:", PATH + ".bak_ogrender"); return 0
if __name__ == "__main__": sys.exit(main())
