# -*- coding: utf-8 -*-
"""
zv_tmdb — מפתח גיבוי ל-TMDB, ופוסטרים מ-TMDB לקיר של הפתיח.

1. מפתח גיבוי: בודק כל כמה דקות את המפתח הראשי. אם TMDB דוחה אותו (401/403) —
   כל השרת עובר למפתח הבא, וחוזר לראשי כשהוא שוב תקין. כל הקוד הקיים קורא את
   TMDB_API_KEY בזמן הקריאה, ולכן לא שונתה בו אף שורה.
   תקלת רשת או עומס אינם סיבה להחלפה (מגבלת הקצב של TMDB היא לפי כתובת השרת,
   לא לפי מפתח) — שם ממתינים.
2. GET /content/wall — פוסטרים פופולריים מ-TMDB, נבחרים פעם ביום ונשמרים בקובץ.
   אותו מבנה כמו /content/lite (title, thumbnail_url). המפתח לא יוצא מהשרת.

מפתחות גיבוי (לא ב-git): DATA_DIR/tmdb_keys.json  ["...", "..."]
"""
import asyncio
import json
import os
import random
import time

EVERY = 300
API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/w342"
QUERIES = (
    ("movie", {"certification_country": "US", "certification.lte": "PG-13", "without_genres": "27,10749"}),
    ("tv", {"with_genres": "10759|16|10751|10762|99|9648", "without_genres": "10766,10764"}),
)
PAGES = 3


def attach(ns):
    api, log, httpx = ns["api"], ns["log"], ns["httpx"]
    keys_file, wall_file = ns["DATA_DIR"] / "tmdb_keys.json", ns["DATA_DIR"] / "tmdb_wall.json"
    primary = ns.get("TMDB_API_KEY", "")
    lock = asyncio.Lock()
    st = {"wall": None, "retry": 0.0, "task": None}

    def keys():
        try:
            extra = json.loads(keys_file.read_text(encoding="utf-8"))
        except Exception:
            extra = []
        return list(dict.fromkeys(k for k in [primary, *extra] if k))

    async def alive(cx, key):
        """True תקין · False נדחה · None לא ידוע (רשת/עומס)."""
        try:
            r = await cx.get(f"{API}/configuration", params={"api_key": key})
            return True if r.status_code == 200 else False if r.status_code in (401, 403) else None
        except Exception:
            return None

    async def check():
        ks = keys()
        if len(ks) < 2:
            return
        async with httpx.AsyncClient(timeout=12) as cx:
            for i, k in enumerate(ks):
                ok = await alive(cx, k)
                if ok is None:
                    return                              # אין תשובה ברורה — נשארים עם מה שיש
                if ok:
                    if ns.get("TMDB_API_KEY") != k:
                        ns["TMDB_API_KEY"] = k
                        log.warning("tmdb: עברתי ל%s", "מפתח הראשי" if i == 0 else f"מפתח גיבוי {i}")
                    return
                log.warning("tmdb: %s נדחה", "המפתח הראשי" if i == 0 else f"מפתח גיבוי {i}")

    async def build():
        out, seen = [], set()
        async with httpx.AsyncClient(timeout=12) as cx:
            for kind, q in QUERIES:
                for page in range(1, PAGES + 1):
                    r = await cx.get(f"{API}/discover/{kind}", params={
                        "api_key": ns["TMDB_API_KEY"], "language": "he-IL", "page": page,
                        "sort_by": "popularity.desc", "include_adult": "false", "vote_count.gte": 100, **q})
                    if r.status_code in (401, 403):
                        await check()
                        r.raise_for_status()
                    if r.status_code != 200:
                        break
                    for it in r.json().get("results") or []:
                        p, t = it.get("poster_path"), it.get("title") or it.get("name")
                        if p and t and not it.get("adult") and p not in seen:
                            seen.add(p)
                            out.append({"title": t, "thumbnail_url": IMG + p})
        random.shuffle(out)
        return out

    async def wall():
        day = time.strftime("%Y-%m-%d")
        if st["wall"] is None:
            try:
                st["wall"] = json.loads(wall_file.read_text(encoding="utf-8"))
            except Exception:
                st["wall"] = {}
        if st["wall"].get("day") == day or time.time() < st["retry"] or not ns.get("TMDB_API_KEY"):
            return st["wall"].get("list") or []
        async with lock:
            if st["wall"].get("day") != day and time.time() >= st["retry"]:
                st["retry"] = time.time() + 120         # כשל לא יציף את TMDB
                for _ in range(2):                      # פעם שנייה — אחרי מעבר למפתח הגיבוי
                    try:
                        got = await build()
                    except Exception as ex:
                        # בלי הודעת השגיאה עצמה: יש בה את הכתובת עם המפתח
                        log.warning("tmdb wall: %s", type(ex).__name__)
                        continue
                    if len(got) >= 20:
                        st["wall"] = {"day": day, "list": got}
                        tmp = str(wall_file) + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as f:
                            json.dump(st["wall"], f, ensure_ascii=False)
                        os.replace(tmp, wall_file)
                    break
        return st["wall"].get("list") or []

    @api.get("/content/wall")
    async def content_wall():
        return ns["JSONResponse"](await wall(), headers={"Cache-Control": "private, max-age=3600"})

    async def loop():
        while True:
            try:
                await check()
                await wall()
            except Exception as ex:
                log.warning("tmdb: %s", type(ex).__name__)
            await asyncio.sleep(EVERY)

    @api.on_event("startup")
    async def _zv_tmdb_start():
        st["task"] = asyncio.create_task(loop())
    return {"check": check, "wall": wall, "keys": keys}
