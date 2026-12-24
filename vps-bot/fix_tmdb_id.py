#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZOVEX · חיפוש TMDB לפי מזהה: בתיבת החיפוש בפאנל אפשר לכתוב מספר (2661) או
להדביק קישור (themoviedb.org/movie/2661-batman, /tv/1399). מספר בלבד → מחפש
גם סרט וגם סדרה ומחזיר את מה שקיים. חיפוש לפי שם נשאר בדיוק כמו שהיה.
  python3 fix_tmdb_id.py [--check|--revert]        (MAIN_PY=/opt/zovex-bot/main.py)
"""
import os, shutil, sys
PATH = os.environ.get("MAIN_PY", "/opt/zovex-bot/main.py")
MARKER = "[tmdb_by_id]"
ANCHOR = '@api.get("/admin/tmdb")'
OLD = '    return {"results": await tmdb_search(q)}\n'
NEW = ('    _byid = await _tmdb_by_id(q)   # [tmdb_by_id]\n'
       '    if _byid is not None:\n'
       '        return {"results": _byid}\n' + OLD)
BLOCK = r'''# ── [tmdb_by_id] חיפוש TMDB לפי מזהה או קישור ─────────────────────────────────
def _tmdb_id_query(q: str):
    """(סוגים, מזהה) אם q הוא מזהה/קישור של TMDB, אחרת None."""
    s = (q or "").strip()
    m = re.search(r"themoviedb\.org/(movie|tv)/(\d+)", s)
    if m:
        return [m.group(1)], int(m.group(2))
    m = re.fullmatch(r"(?:(movie|tv|סרט|סדרה)\s*[:/ ]\s*)?(\d{1,9})", s, flags=re.I)
    if m:
        k = (m.group(1) or "").lower()
        kinds = ["movie"] if k in ("movie", "סרט") else ["tv"] if k in ("tv", "סדרה") else ["movie", "tv"]
        return kinds, int(m.group(2))
    return None


async def _tmdb_by_id(q: str):
    p = _tmdb_id_query(q)
    if p is None or not TMDB_API_KEY:
        return None
    kinds, tid = p
    out = []
    async with httpx.AsyncClient(timeout=12) as cx:
        for mt in kinds:
            he = en = None
            for lang in ("he", "en-US"):
                try:
                    r = await cx.get(f"https://api.themoviedb.org/3/{mt}/{tid}",
                                     params={"api_key": TMDB_API_KEY, "language": lang})
                except Exception:
                    continue
                if r.status_code == 200:
                    if lang == "he":
                        he = r.json()
                    else:
                        en = r.json()
            it = he or en
            if not it:
                continue
            en = en or {}
            title = it.get("title") or it.get("name") or en.get("title") or en.get("name") or ""
            date = it.get("release_date") or it.get("first_air_date") or ""
            out.append({
                "tmdb_id": tid, "type": mt, "title": title, "year": date[:4],
                "en_title": en.get("title") or en.get("name") or "",
                "poster": (TMDB_IMG + it["poster_path"]) if it.get("poster_path") else "",
                "backdrop": (TMDB_IMG_BACKDROP + it["backdrop_path"]) if it.get("backdrop_path") else "",
                "overview": (it.get("overview") or en.get("overview") or "")[:300],
                "original": it.get("original_title") or it.get("original_name") or "",
                "genre_ids": [g.get("id") for g in (it.get("genres") or []) if g.get("id")],
                "origin": it.get("origin_country") or [c.get("iso_3166_1") for c in (it.get("production_countries") or [])],
                "lang": (it.get("original_language") or "").lower(),
            })
    return out


'''


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    src = open(PATH, encoding="utf-8").read()
    if arg == "--revert":
        if MARKER not in src:
            print("אין מה לשחזר"); return 0
        out = src.replace(NEW, OLD)
        i = out.index("# ── [tmdb_by_id]"); j = out.index(ANCHOR, i)
        open(PATH, "w", encoding="utf-8").write(out[:i] + out[j:]); print("✓ הוסר"); return 0
    if MARKER in src:
        print("✓ כבר מותקן"); return 0
    for need in ("TMDB_API_KEY", "TMDB_IMG ", "TMDB_IMG_BACKDROP", "import httpx"):
        assert need in src, f"חסר ב-main.py: {need}"
    assert src.count(ANCHOR) == 1, "לא נמצא /admin/tmdb"
    i = src.index(ANCHOR); j = src.index(OLD, i)
    assert j - i < 400, "/admin/tmdb שונה — לא נוגעים"
    out = src[:i] + BLOCK + src[i:j] + NEW + src[j + len(OLD):]
    compile(out, "main.py", "exec")
    if arg == "--check":
        print("✓ בדיקה עברה — לא נכתב כלום"); return 0
    shutil.copy2(PATH, PATH + ".bak_tmdb_id")
    open(PATH, "w", encoding="utf-8").write(out); print("✓ הוחל"); return 0


if __name__ == "__main__":
    sys.exit(main())
