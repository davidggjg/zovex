# בדיקות לייבוא הנפרד, מול שרת אמיתי מקומי ו-TMDB, עם טלגרם מדומה.
#   ZV_DIR=<עותק של הבוט עם .env ו-data/content.json> ZV_API=http://127.0.0.1:8077 PYTHONPATH=<kurigram> python3 scripts/test_import.py
import asyncio, builtins, json, os, shutil, sys
from types import SimpleNamespace as NS
os.environ.update(ZV_FG="1", ZV_RETRY="1", ZV_PER_MIN="60000"); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../vps-bot"))
import zv_import as I
ok = bad = 0
def check(name, c, more=""):
    global ok, bad
    ok, bad = ok + bool(c), bad + (not c); print("✓" if c else "✗", name, "" if c else more)
D = I.F.data_dir(); shutil.rmtree(D + "/import2", ignore_errors=True)
SRC, OURS = -1000000005, -1000000009
def msg(i, fn, cap="", dur=0, uid=None, size=10 ** 9): return NS(id=i, caption=cap, video=None, document=NS(file_name=fn, mime_type="video/mp4", file_unique_id=uid or f"u{i}", height=1080 if "1080" in fn else 720, duration=dur, file_size=size))
NEW = {1396, 2316, 27205, 244786, 279, 289, 603}              # כותרים שהבדיקה מביאה: יורדים קודם מעותק הבדיקה
cat = I.F.catalog(); names = {e.get("series_name") for e in cat if e.get("tmdb_id") in (1396, 2316) and e.get("series_name")}
gone = [e for e in cat if e.get("tmdb_id") in NEW or e.get("series_name") in names or (e.get("series_name") == "דקסטר" and int(e.get("season_number") or 0) == 2 and int(e["episode_number"]) in (3, 7))]
I.post(delete_ids=[e["id"] for e in gone])
start0 = I.F.catalog(); dex = [e for e in start0 if e.get("series_name") == "דקסטר"]
have = {(int(e.get("season_number") or 1), int(e["episode_number"])) for e in dex}; drop = (2, 3)
src = [msg(1, "", "סתם טקסט")]; src[0].document = None
n = 10
for s, c in ((1, 7), (2, 13)):                       # סדרה חדשה, שתי איכויות, ומדובב
    for e in range(1, c + 1):
        src += [msg(n, f"Breaking.Bad.S{s:02}E{e:02}.1080p.mkv"), msg(n + 1, f"שובר שורות עונה {s} פרק {e} 720p.mp4")]; n += 2
src += [msg(200, "Inception.2010.1080p.BluRay.mkv", dur=148 * 60), msg(201, "התחלה 2010.mp4", dur=148 * 60), msg(202, "סרט שלא קיים בכלל בעולם 2019.mkv"), msg(203, "Whiplash trailer.mp4"),
        msg(204, "וידאו.mp4", dur=20), msg(205, "The.Matrix.1999.1080p.mkv", dur=20 * 60), msg(206, "Whiplash.2014.1080p.mkv", dur=107 * 60), msg(207, "Casablanca.1942.mkv", dur=102 * 60), msg(208, "Parasite.2019.mkv", dur=133 * 60, uid="ours")]
src += [msg(300 + k, f"דקסטר עונה {drop[0]} פרק {k}.mkv") for k in range(1, 13)]
ours = [msg(5, "x.mkv", uid="ours")]
class Flood(Exception): value = 1
class FakeTg:
    name, sent, mode, calls = "בדיקה", [], "", 0
    async def history(s, ch, below=0):
        for m in sorted(src if ch == SRC else ours, key=lambda m: -m.id):
            if not below or m.id < below: yield m
    async def forward(s, a, b, ids):
        FakeTg.calls += 1; byid = {m.id: m for m in src}; out = []
        if FakeTg.mode == "protected": raise type("ChatForwardsRestricted", (Exception,), {})()
        for i in ids:
            if i not in byid: out.append(None); continue
            k = max(m.id for m in ours) + 1; d = byid[i].document; ours.append(msg(k, d.file_name, uid=d.file_unique_id)); FakeTg.sent.append(d.file_unique_id); out.append(k)
        if FakeTg.mode == "lost": FakeTg.mode = ""; raise TimeoutError()
        if FakeTg.mode == "stop": FakeTg.mode = ""; I.HALT.append(1)
        return out
    async def close(s): pass
CHAT = NS(id=SRC, title="מאגר בדיקה", has_protected_content=False)
async def connect(s, d): return FakeTg(), CHAT, [OURS]
I.connect, I.our_channels, I.active, I.start = connect, lambda: [OURS], lambda: False, lambda: asyncio.run(I.run())
I.nap = lambda s: asyncio.sleep(0)
def menu(*ans):
    it = iter(ans); asked = []
    def inp(q=""): asked.append(q); return next(it)
    builtins.input = inp; I.HALT.clear(); I.RUNNING = False
    try: I.main([])
    except SystemExit as e: asked.append(f"יציאה: {e.code}"); print("   ", e.code)
    return asked
mine = lambda: [e for e in I.F.catalog() if str(e.get("channel_id")) == str(OURS)]
rep = lambda: open(D + "/import2/report.txt").read()

menu(str(SRC), "", "", ""); r = rep(); check("בלי אישור לא קורה כלום", not FakeTg.sent and len(I.F.catalog()) == len(start0))
check("לא ודאי: סרט שלא קיים, ואורך לא מתאים", "שלא קיים" in r.split("לא ודאי")[1] and "האורך לא מתאים" in r, r)
check("סדרה שכבר באתר: רק שני הפרקים שחסרים", "דקסטר (2006) · 2 פרקים" in r and "משלים סדרה קיימת" in r, r)
menu("1", "", "2", "y"); c = mine(); check("מגבלה 2: רק מה שנכנס שלם", len(c) == 2 and not any(e.get("tmdb_id") == 1396 for e in c), str([e["title"] for e in c]))
check("מגבלה נשמרה בהעתקה", len(FakeTg.sent) == 2)
FakeTg.mode = "lost"; menu("1", "", "", "y"); c = mine(); bb = [e for e in c if e.get("tmdb_id") == 1396]
check("סדרה שלמה, פעם אחת כל פרק", sorted((e["season_number"], e["episode_number"]) for e in bb) == [(1, e) for e in range(1, 8)] + [(2, e) for e in range(1, 14)], str(len(bb)))
check("תשובה שאבדה לא מכפילה", len(FakeTg.sent) == len(set(FakeTg.sent)), str(len(FakeTg.sent)))
check("נבחרה 1080", all("1080" in next(m for m in src if m.document and m.document.file_unique_id == e["file_unique_id"]).document.file_name for e in bb))
check("פרטי הסדרה זהים בכל הפרקים", len({(e["series_name"], e["custom_slug"], e["category"], e["thumbnail_url"]) for e in bb}) == 1 and bb[0]["category"], str(bb[0]))
dx = [e for e in c if e.get("series_name") == "דקסטר"]; check("הפרקים החסרים נכנסו לסדרה הקיימת", sorted(e["episode_number"] for e in dx) == [3, 7] and {e["custom_slug"] for e in dx} == {dex[0]["custom_slug"]} and {e["category"] for e in dx} == {dex[0]["category"]}, str(dx[:1]))
mv = {e["tmdb_id"]: e for e in c if not e.get("series_name")}; check("סרטים: כל אחד פעם אחת ולא מה שכבר אצלנו", 496243 not in mv and len(mv) == len([e for e in c if not e.get("series_name")]), str(list(mv)))
check("קישור בצורה של האתר", all(e["video_url"] == f"%BASE%/stream/{OURS}/{e['channel_msg_id']}" and e["type"] == "telegram" for e in c))
check("מזהים וכתובות ייחודיים", len({e["id"] for e in I.F.catalog()}) == len(I.F.catalog()) and not {e["custom_slug"].lower() for e in mv.values()} & {str(e.get("custom_slug")).lower() for e in start0})
check("שאר הקטלוג לא השתנה", [e for e in I.F.catalog() if str(e.get("channel_id")) != str(OURS)] == start0)
print("   ", {k: c[0].get(k) for k in ("id", "title", "category", "year", "custom_slug", "en_title")}, "|", bb[0]["id"], bb[0]["series_name"], bb[0]["custom_slug"], bb[0]["category"])
k = FakeTg.calls; menu("1", ""); check("הרצה חוזרת: אין מה להביא", FakeTg.calls == k)
builtins.input = lambda q="": "y"; I.undo(); check("ביטול מוריד רק את הייבוא האחרון", len(mine()) == 2 and len(I.F.catalog()) == len(start0) + 2)
k = len(FakeTg.sent); I.CHUNK, I.SAVE_AT = 5, 7; FakeTg.mode = "stop"; menu("1", "", "", "y"); check("אחרי ביטול: מה שכבר הועתק לא מועתק שוב", len(FakeTg.sent) == k)
src += [msg(400 + i, f"The Office S03E{i:02} 1080p.mkv") for i in range(1, 23)] + [msg(450, "Amadeus.1984.mkv", dur=160 * 60)]
FakeTg.mode = "stop"; b4 = len(mine()); menu("1", "", "", "y"); st = I.load("status.json", {}); mid = len(mine()); check("עצירה באמצע שומרת מה שהועתק", st["state"] == "נעצר" and mid == b4 + 5, f"{st} {mid} {b4}")
src[:] = [m for m in src if m.id != 450 and m.id != 410]
menu(""); st = I.load("status.json", {}); job = I.load("run.json", {}); check("המשך משלים, ומדלג על מה שנמחק מהמאגר", st["state"] == "נגמר" and len(job["saved"]) + len(job["gone"]) == st["total"] and len(job["gone"]) >= 1, str(st))
check("אין העתקה כפולה בסך הכול", len(FakeTg.sent) == len(set(FakeTg.sent)))
src += [msg(410, "The Office S03E10 1080p.mkv", uid="new410")]; src[-1].id = 499
menu("1", "", "", "y"); check("פרק חדש בודד מזוהה לפי שאר הסדרה", [(e["series_name"], e["episode_number"]) for e in mine() if e["file_unique_id"] == "new410"] == [(next(e["series_name"] for e in mine() if e["tmdb_id"] == 2316), 10)], rep())
src += [msg(500, "The.Matrix.1999.1080p.mkv", dur=136 * 60)]; FakeTg.mode = "protected"; a = menu("1", "", "", "y"); job = I.load("run.json", {}); check("מכל הקבצים של הסרט נבחר הארוך הנכון", [f["msg"] for i in job["items"] for f in i["files"]] == [500], str(job["items"])[:300]); check("מאגר חסום: עוצר ולא מנסה לעקוף", "חוסם" in a[-1] and len(FakeTg.sent) == len(set(FakeTg.sent)), str(a[-1]))
FakeTg.mode = ""; CHAT.has_protected_content = True; a = menu("n", "1", ""); check("מאגר חסום מזוהה כבר בסריקה", "חוסם" in a[-1]); CHAT.has_protected_content = False

# הקוד שמדבר עם טלגרם, עם הספרייה האמיתית
from pyrogram.errors import FloodWait
from pyrogram.raw import types
class Cl:
    n = 0
    async def get_chat_history(s, ch, offset_id=0):
        for i in range((offset_id or 11) - 1, 0, -1):
            if i == 5 and s.n < 2: s.n += 1; raise FloodWait(1) if s.n == 1 else ConnectionError()
            yield NS(id=i)
    async def resolve_peer(s, x): return types.InputPeerChannel(channel_id=1, access_hash=1)
    async def invoke(s, q, **k):
        q.write(); s.q = q
        if s.n < 3: s.n += 1; raise FloodWait(1)
        return NS(updates=[types.UpdateMessageID(id=70 + i, random_id=r) for i, r in reversed(list(enumerate(q.random_id))) if i != 1])
async def tg():
    real = asyncio.sleep; asyncio.sleep = lambda s: real(0); c = Cl(); t = I.Tg(c, "x")
    try: return [m.id async for m in t.history(1)], await t.forward(1, 2, [7, 8, 9]), c.q
    finally: asyncio.sleep = real
I.HALT.clear(); h, f, q = asyncio.run(tg()); check("סריקה ממשיכה אחרי המתנה וניתוק, בלי חור ובלי כפל", h == list(range(10, 0, -1)), str(h)); check("העתקה: סדר נכון, וחסר מסומן", f == [70, None, 72] and q.drop_author, str(f))
for s, w in (("@abcde", "abcde"), ("https://t.me/abcde/55", "abcde"), ("https://t.me/c/" + "123456/7", -100123456), ("-100123456", -100123456), ("https://t.me/" + "+AbC", "https://t.me/" + "+AbC"), ("שלום", None)): check("מקור " + s[:14], I.parse_src(s) == w, str(I.parse_src(s)))
print(f"\n{ok} עברו, {bad} נכשלו"); sys.exit(bool(bad))
