import asyncio, collections, os, pathlib, random, sys, tempfile, threading, time, unittest
from types import SimpleNamespace as NS
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(SOURCE_ID="-1001", BACKUP_ID="-1002", MANAGERS="11 12 13 14", API_ID="1")
sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from app import bot, config as C
from app.db import DB
from app.engine import Runner, scanner
from app.errors import *

C.make_dirs(); C.DISK_RESERVE = 0; T = .002


def new(paced=0):
    db = DB(C.DB_PATH); db.put("paced", paced); return db


class World:
    def __init__(s, n):
        s.src = {i * 3: "f%d" % (i % (n // 2)) for i in range(1, n + 1)}   # כל שם מופיע פעמיים בכוונה
        s.who, s.dst, s.rids, s.log, s.chaos, s.next = [], {}, set(), [], True, 100


class Fake:
    def __init__(s, w, id): s.w, s.id = w, id
    async def io(s, p=.04):
        await asyncio.sleep(random.random() * .003)
        if s.w.chaos and random.random() < p:
            raise random.choice([Net("x"), Flood(0), Net("y")])
    async def connect(s): return "acc%d" % s.id, s.id >= 100
    async def check_access(s): pass
    async def close(s, logout=False): pass
    async def scan(s, cur):
        for i in sorted(s.w.src):
            if i > cur: yield [(i, s.w.src[i], C.LIMIT + 1 if s.w.src[i].startswith("BIG") else 1000)], i
    async def fetch(s, i): await s.io(); return NS(id=i, name=s.w.src[i]) if i in s.w.src else None
    async def last_backup_id(s): return max(s.w.dst, default=0)
    async def find_copy(s, m, after, taken):
        await s.io()
        return next((d for d, n in sorted(s.w.dst.items()) if d > after and n == m.name and not taken(d)), None)
    async def download(s, m, path, p):
        path.write_text("x"); await s.io(); p(1000)
    async def upload(s, path, name, p): s.w.who.append((s.id, name)); await s.io(); p(1000); return name
    async def build_media(s, m, h): return h
    async def send(s, m, media, rid):
        if s.w.chaos and random.random() < .03: raise Rejected("no")
        if (s.id, rid) in s.w.rids: return None
        s.w.next += 1; s.w.dst[s.w.next] = m.name; s.w.rids.add((s.id, rid)); s.w.log.append(m.id)
        if s.w.chaos and random.random() < .15: raise Net("sent but lost")   # עלה, אבל התשובה אבדה
        return s.w.next


class Tests(unittest.TestCase):
    def setUp(s):
        for f in C.DATA.glob("backup.db*"): f.unlink()

    def go(s, w, db, secs, ids=(1, 2, 3, 4), late=None, until_done=True):
        async def main():
            nonlocal late
            rs = {}
            def add(i):
                db.add_account(i, "a%d" % i, 0); rs[i] = Runner(db, i, Fake(w, i), T); return asyncio.ensure_future(rs[i].run())
            ts = [add(i) for i in ids] + [asyncio.ensure_future(scanner(db, rs, T))]
            end = time.time() + secs
            while time.time() < end:
                await asyncio.sleep(.01)
                if late and len(w.dst) > 20: ts.append(add(late)); late = None
                st = db.stats()
                if until_done and db.get("scanned") and not st["pending"][0] and not st["working"][0]: break
            for t in ts: t.cancel()
            await asyncio.gather(*ts, return_exceptions=True)
        asyncio.run(main())

    def test_no_duplicates_or_losses_under_chaos(s):
        for seed in range(6):
            s.setUp(); random.seed(seed); w = World(200); db = new(); db.put("running", 1)
            for _ in range(4):                      # הריגות באמצע והפעלה מחדש
                s.go(w, db, .15, until_done=False)
                db.x("UPDATE files SET status='working' WHERE msg_id IN (SELECT msg_id FROM files WHERE status='pending' LIMIT 2)")
                db.recover()
            for _ in range(5): db.retry_failed(); s.go(w, db, 30, late=9)
            s.assertEqual(db.stats()["done"][0], 200)
            s.assertEqual(collections.Counter(w.dst.values()), collections.Counter(w.src.values()))
            s.assertEqual(list(C.TMP.iterdir()), [])

    def test_stop_finishes_then_idles_and_resumes(s):
        w = World(100); w.chaos = False; db = new()
        s.go(w, db, .1, until_done=False); s.assertEqual(len(w.dst), 0)
        db.put("running", 1); s.go(w, db, 30); s.assertEqual(len(w.dst), 100)
        s.assertEqual(db.one("SELECT COUNT(*) n FROM events")["n"] <= 1, True)

    def test_ordered(s):
        w = World(100); w.chaos = False; db = new(); db.put("running", 1); db.put("ordered", 1)
        s.go(w, db, 30); s.assertEqual(w.log, sorted(w.log)); s.assertEqual(len(w.log), 100)

    def test_big_files_wait_for_premium(s):
        db = new(); db.add_files([(1, "big", C.LIMIT + 1), (2, "ok", 5)], 2)
        s.assertEqual(db.claim(1, C.LIMIT)["msg_id"], 2); s.assertEqual(db.claim(2, C.LIMIT_PREMIUM)["msg_id"], 1)
        s.assertIsNone(db.claim(3, C.LIMIT_PREMIUM))

    def paced(s, gap=0, small=60, big=12):
        w = World(4); w.chaos = False
        w.src = {i: ("BIG%d" if i % 6 == 0 else "s%d") % i for i in range(1, small + big + 1)}
        C.SMALL_GAP = C.BIG_GAP = C.BIG_BREAK = C.EXTRA_GAP = (gap, gap)
        return w, new(1)

    def test_quota_rotation_and_premium(s):
        w, db = s.paced(); db.put("running", 1); s.go(w, db, 6, ids=(1, 2, 3, 100), until_done=False)
        sm = [i for i, n in w.who if n[0] == "s"]; bg = [i for i, n in w.who if n[0] == "B"]
        s.assertEqual((len(sm), len(bg)), (40, 10)); s.assertEqual(set(bg), {100}); s.assertNotIn(100, sm)
        first = sm.index(1); s.assertTrue(all(sm[k] == sm[k + 3] for k in range(5, len(sm) - 3)), sm)
        s.assertEqual(sorted(collections.Counter(sm).values()), [13, 13, 14])
        self_why = {a["id"]: a["detail"] for a in db.all("SELECT * FROM accounts")}
        s.assertEqual(set(self_why.values()), {"המכסה להיום הושלמה"}); s.assertIn("40 מתוך 40", bot.home(db)[0]); s.assertIn("10 מתוך 10", bot.home(db)[0])
        db.recover(); s.go(w, db, .5, ids=(1, 2, 3, 100), until_done=False); s.assertEqual(len(w.who), 50)   # הפעלה מחדש לא מאפסת
        db.x("UPDATE files SET done_at=done_at-86400"); s.go(w, db, 6, ids=(1, 2, 3, 100)); s.assertEqual(db.stats()["done"][0], 72)   # למחרת

    def test_dead_account_is_skipped(s):
        w, db = s.paced(small=20, big=0); db.put("running", 1); db.add_account(2, "x", 0); db.acc(2, state="loggedout")
        s.go(w, db, 6, ids=(1, 3)); s.assertEqual({i for i, n in w.who if n[0] == "s"}, {1, 3})
        s.assertEqual(sum(n[0] == "s" for _, n in w.who), 17)

    def test_account_caps(s):
        w, db = s.paced(small=80, big=0); db.put("running", 1); cnt = lambda: collections.Counter(i for i, _ in w.who)
        for i, c in ((1, 20), (2, 10), (3, 10)): db.add_account(i, "a%d" % i, 0); db.acc(i, day_max=c)
        s.go(w, db, 5, ids=(1, 2, 3), until_done=False); s.assertEqual(cnt(), {1: 20, 2: 10, 3: 10})
        q = [i for i, _ in w.who]; s.assertTrue(all(4 <= q[k:k + 10].count(1) <= 6 for k in range(0, 31)), q)     # מפוזר, לא ברצף בסוף
        db.put("small_day", 60); s.go(w, db, .6, ids=(1, 2, 3), until_done=False); s.assertEqual(sum(cnt().values()), 40)
        s.assertEqual({a["detail"] for a in db.all("SELECT * FROM accounts")}, {"המכסה של החשבון להיום הושלמה"})
        db.put("small_day", 40); db.add_extra(0, 5); s.go(w, db, 2, ids=(1, 2, 3), until_done=False); s.assertEqual(cnt(), {1: 25, 2: 10, 3: 10})
        db.x("UPDATE files SET done_at=done_at-86400"); db.put("extra0", "0:0:0"); s.go(w, db, 4, ids=(1, 2, 3), until_done=False); s.assertEqual(sum(cnt().values()), 67); s.assertTrue(10 < cnt()[2] <= 20 and 10 < cnt()[3] <= 20 and cnt()[1] <= 45, cnt())   # למחרת מתאפס
        b = bot.Bot(lambda m, **k: {"message_id": 7}, db); g = lambda: db.one("SELECT day_max d FROM accounts WHERE id=2")["d"]
        b.press(1, 7, "cap:2:1"); s.assertEqual(g(), 11); b.press(1, 7, "cap:2:-1"); b.press(1, 7, "cap:2:0"); s.assertEqual(g(), 0); b.press(1, 7, "cap:2:1"); s.assertEqual(g(), 10); b.press(1, 7, "cap:404:1")
        s.assertIn("מכסה אישית", bot.account(db, 2)[0])

    def test_capped_account_offline_or_snoozed(s):
        w, db = s.paced(small=80, big=0); db.put("running", 1)
        for i, c in ((1, 20), (2, 10), (3, 10)): db.add_account(i, "a", 0); db.acc(i, day_max=c)
        db.acc(1, snooze=time.time() + 99); s.go(w, db, 3, ids=(1, 2, 3), until_done=False)
        s.assertEqual(collections.Counter(i for i, _ in w.who), {2: 10, 3: 10})                                   # הצעירים לא מפצים על הוותיק

    def test_extra(s):
        w, db = s.paced(small=80, big=16); db.put("running", 1); ids = (1, 2, 3, 100); n = lambda k: sum(x[0] == k for _, x in w.who)
        s.go(w, db, 4, ids=ids, until_done=False); s.assertEqual((n("s"), n("B")), (40, 10))
        b = bot.Bot(lambda m, **k: {"message_id": 7}, db); s.assertIn("'ex'", str(bot.home(db)[1])); b.press(1, 7, "ex"); b.press(1, 7, "ex:1")
        s.assertIn("5", b.press(1, 7, "exs:0:5")); s.assertIn("3", b.press(1, 7, "exs:1:3")); s.assertIn("40 מתוך 45", bot.home(db)[0]); s.assertIn("10 מתוך 13", bot.home(db)[0])
        db.recover(); s.go(w, db, 2, ids=ids, until_done=False); s.assertEqual((n("s"), n("B")), (45, 13)); s.assertEqual((db.extra(0), db.extra(1)), ((5, 0), (3, 0)))
        s.assertEqual([db.add_extra(1, 10), db.add_extra(1, 10), db.add_extra(0, 10), db.add_extra(0, 10)], [7, 0, 10, 5]); s.assertIn("מקסימום", bot.extra(db, "1")[0])
        b.press(1, 7, "lim:small:5"); s.assertEqual((db.base(0), db.quota(0)), (45, 65))
        db.put("extra0", "%d:9:9" % (time.time() - 200000)); s.assertEqual((db.extra(0), db.quota(0)), ((0, 0), 45))   # למחרת מתאפס

    def test_extra_gaps(s):
        w, db = s.paced(); C.SMALL_GAP, C.EXTRA_GAP = (720, 1680), (180, 360); at = lambda: float(db.get("small_at")) - time.time()
        db.rest(5); s.assertGreater(at(), 700); db.add_extra(0, 3); s.assertLess(at(), 0)                                # מתחיל מיד
        db.rest(5); s.assertTrue(170 < at() < 361); db.rest(5); s.assertTrue(170 < at() < 361); db.rest(5); s.assertGreater(at(), 700)
        db.add_extra(0, 5); db.rest(5, flood=True); s.assertGreater(at(), 700); s.assertEqual(db.extra(0), (8, 0))       # טלגרם ביקשה להאט

    def test_big_break_fits_quota(s):
        C.BIG_BREAK = (16200, 19800); db = new(1); seen = {}
        for q in (5, 10, 12, 15, 20): db.put("big_day", q); a, b = db.big_break(); seen[q] = (a + b) / 2 / 3600
        s.assertEqual((seen[5], seen[10]), (5, 5)); s.assertTrue(2.9 < seen[15] < 3.5 and 1.8 < seen[20] < 2.3, seen)
        s.assertGreaterEqual(24 / (seen[20] + 1.4) * 3, 20)                                                   # מספיק ל-20 ביממה
        import subprocess
        r = subprocess.run([sys.executable, "-B", "-m", "app.cli", "limit", "big", "15", "small", "40", "7", "3"], cwd=str(pathlib.Path(__file__).parents[1]), capture_output=True, text=True, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        s.assertEqual((db.base(1), db.base(0)), (15, 40)); s.assertIn("עוד לא מחובר", r.stdout)

    def test_batches_and_gaps(s):
        w, db = s.paced(); C.SMALL_GAP, C.BIG_GAP, C.BIG_BREAK = (720, 1680), (600, 1200), (16200, 19800); db.add_account(100, "p", 1); db.add_account(1, "a", 0); db.add_account(2, "b", 0); db.x("UPDATE accounts SET state='ready'")
        db.add_files([(i, "b", C.LIMIT + 1) for i in range(1, 9)] + [(50, "s", 5), (51, "s", 5)], 99); got = []
        for _ in range(4):
            r = db.claim(100, C.LIMIT_PREMIUM, True); s.assertIsNotNone(r); s.assertIsNone(db.claim(100, C.LIMIT_PREMIUM, True))
            db.done(r["msg_id"], None); db.rest(r["size"]); got.append(float(db.get("big_at")) - time.time())
            s.assertIsNone(db.claim(100, C.LIMIT_PREMIUM, True)); s.assertEqual(db.why[0], "הפסקה"); db.put("big_at", 0)
        s.assertTrue(all(590 < got[k] < 1201 for k in (0, 1, 3))); s.assertTrue(16190 < got[2] < 19801)
        s.assertIsNone(db.claim(2, C.LIMIT)); r = db.claim(1, C.LIMIT); s.assertEqual(r["msg_id"], 50); db.done(50, None); db.rest(5); s.assertIsNone(db.claim(2, C.LIMIT))
        s.assertTrue(700 < float(new(1).get("small_at")) - time.time() < 1681)

    def snooze_run(s, ids, stop_in, during, premium_file=True):
        """מפעיל הפסקה באמצע קובץ, ומחזיר כמה חלקים עברו בזמן ההפסקה."""
        w, db = s.paced(small=0 if premium_file else 6, big=1 if premium_file else 0)
        w.src = {1: "BIG1"} if premium_file else {i: "s%d" % i for i in range(1, 7)}
        db.put("running", 1); me = ids[0]; seen = {"download": 0, "upload": 0, "starts": 0}
        class Parts(Fake):
            async def steps(t, phase, p):
                for _ in range(20):
                    await p.gate(); await asyncio.sleep(.004); seen[phase] += t.id == me; p((C.LIMIT + 1) // 20 if premium_file else 50)
            async def download(t, m, path, p): path.write_text("x"); await t.steps("download", p)
            async def upload(t, path, name, p):
                seen["starts"] += t.id == me; assert path.exists(); await t.steps("upload", p); w.who.append((t.id, name)); return name
        async def main():
            rs = {}
            for i in ids: db.add_account(i, "a", 0); rs[i] = Runner(db, i, Parts(w, i), T)
            ts = [asyncio.ensure_future(r.run()) for r in rs.values()] + [asyncio.ensure_future(scanner(db, rs, T))]
            end = time.time() + 5
            while seen[stop_in] < 5 and time.time() < end: await asyncio.sleep(.002)
            db.acc(me, snooze=time.time() + 1); await asyncio.sleep(.05); a = dict(seen); w.before = len(w.dst)
            await asyncio.sleep(.6); s.assertEqual(seen, a); s.assertEqual(db.one("SELECT state FROM accounts WHERE id=?", me)["state"], "snoozed")
            s.assertIn("הפסקה עד", bot.acc_line(db.one("SELECT * FROM accounts WHERE id=?", me)))
            during(db, w)
            end = time.time() + 5
            while (db.stats()["pending"][0] or db.stats()["working"][0]) and time.time() < end: await asyncio.sleep(.01)
            for t in ts: t.cancel()
            await asyncio.gather(*ts, return_exceptions=True)
        asyncio.run(main()); s.assertEqual(list(C.TMP.iterdir()), []); return seen, db, w

    def test_snooze_download_continues_in_place(s):
        seen, db, w = s.snooze_run((100,), "download", lambda db, w: s.assertEqual(len(list(C.TMP.iterdir())), 1))
        s.assertEqual((seen["download"], seen["starts"]), (20, 1)); s.assertEqual(len(w.dst), 1)

    def test_snooze_upload_restarts_from_disk(s):
        seen, db, w = s.snooze_run((100,), "upload", lambda db, w: s.assertEqual(len(w.dst), 0))
        s.assertEqual((seen["download"], seen["starts"]), (20, 2)); s.assertEqual(len(w.dst), 1)

    def test_snooze_does_not_block_others(s):
        def during(db, w): s.assertGreater(len(w.dst), w.before); s.assertNotIn(1, [i for i, _ in w.who])
        _, db, w = s.snooze_run((1, 2, 3), "download", during, premium_file=False)
        s.assertEqual(sorted(w.dst.values()), sorted(w.src.values()))

    def send_real(s, m, limit=1024, bad_cover=0):
        """build_media ו-send האמיתיים, מול לקוח מדומה. מחזיר מה נשלח בפועל לטלגרם."""
        from app import tg
        from telethon import errors as te, functions as f, types as t
        out = NS(sent=None, tail=[], covers=0)
        class Cl:
            async def download_media(c, x, file=None, thumb=None): return b"COVER" if isinstance(x, t.Photo) else b"THUMB"
            async def upload_file(c, data, file_name): return (file_name, data)
            async def send_message(c, dst, text, **k): out.tail.append((text, k["formatting_entities"], k["reply_to"]))
            async def __call__(c, r):
                if isinstance(r, f.messages.UploadMediaRequest):
                    out.covers += 1
                    if out.covers <= bad_cover: raise te.ServerError(None, "x")
                    assert r.media.file == ("cover.jpg", b"COVER"); return NS(photo=NS(id=5, access_hash=6, file_reference=b"r"))
                if len(r.message.encode("utf-16-le")) // 2 > limit: raise te.MediaCaptionTooLongError(None)
                out.sent = r; return NS(updates=[t.UpdateMessageID(id=900, random_id=r.random_id)])
        a = tg.Account.__new__(tg.Account); a.client, a.dst = Cl(), t.InputPeerChannel(1, 1)
        async def main(): return await a.send(m, await a.build_media(m, "FILE"), 42)
        old, tg.asyncio.sleep = asyncio.sleep, lambda x: old(0)
        try: s.assertEqual(asyncio.run(main()), 900)
        finally: tg.asyncio.sleep = old
        return out

    def video(s, text="", ents=None, cover=True):
        from telethon import types as t
        doc = t.Document(1, 1, b"", None, "video/mp4", 99, 2, [t.DocumentAttributeVideo(5400, 1920, 1080, supports_streaming=True), t.DocumentAttributeFilename("סרט.mp4")], thumbs=[t.PhotoSize("m", 320, 180, 9)])
        return t.Message(id=3, peer_id=t.PeerChannel(1), date=None, message=text, entities=ents, invert_media=True, media=t.MessageMediaDocument(
            document=doc, spoiler=True, video_timestamp=60, video_cover=t.Photo(8, 8, b"", None, [], 2) if cover else None))

    def test_cover_thumb_caption(s):
        from telethon import types as t
        ents = [t.MessageEntityBold(0, 4), t.MessageEntityTextUrl(5, 5, "https://x.y")]
        r = s.send_real(s.video("כותר תיאור 😀", ents)).sent; d = r.media
        s.assertEqual((r.message, r.entities, r.invert_media), ("כותר תיאור 😀", ents, True))
        s.assertEqual((d.thumb, d.video_cover.id, d.spoiler, d.video_timestamp, d.file), (("thumb.jpg", b"THUMB"), 5, True, 60, "FILE"))
        s.assertEqual((d.attributes[0].duration, d.attributes[0].w, d.attributes[0].supports_streaming, d.attributes[1].file_name), (5400, 1920, True, "סרט.mp4"))
        o = s.send_real(s.video(cover=False)); s.assertEqual((o.covers, o.sent.media.video_cover), (0, None))
        o = s.send_real(s.video(), bad_cover=1); s.assertEqual(o.sent.media.video_cover.id, 5)
        o = s.send_real(s.video("x"), bad_cover=9); s.assertEqual((o.sent.message, o.sent.media.video_cover), ("x", None))

    def test_long_caption_keeps_format(s):
        from telethon import types as t
        text = "😀" * 500 + "ab" * 300; o = s.send_real(s.video(text, [t.MessageEntityBold(990, 100), t.MessageEntityItalic(1500, 10)]))
        s.assertEqual(o.sent.message + "".join(x[0] for x in o.tail), text); s.assertEqual([(e.offset, e.length) for e in o.sent.entities], [(990, 34)])
        s.assertEqual([(type(e).__name__[13:], e.offset, e.length) for e in o.tail[0][1]], [("Bold", 0, 66), ("Italic", 476, 10)]); s.assertEqual(o.tail[0][2], 900)

    def test_snooze_real_transfer_code(s):
        """הקוד האמיתי של ההורדה וההעלאה, מול לקוח מדומה: תוכן זהה, בלי בקשות בזמן ההפסקה."""
        from app import tg
        from telethon.tl import types
        data = os.urandom(30 * C.PART + 77); reqs, parts = [], {}
        class Cl:
            def iter_download(c, doc, offset, **k):
                async def g(): reqs.append("d"); await asyncio.sleep(.005); yield data[offset:offset + C.PART]
                return g()
            async def __call__(c, r): reqs.append("u"); await asyncio.sleep(.005); parts.setdefault(r.file_id, {})[r.file_part] = r.bytes; return True
        a = tg.Account.__new__(tg.Account); a.client = Cl()
        m = NS(id=1, media=NS(document=NS(size=len(data)))); db = new(1); db.add_account(1, "a", 0); r = Runner(db, 1, a, T); path = C.TMP / "1.part"
        async def freeze(n):
            while len(reqs) < n: await asyncio.sleep(.001)
            db.acc(1, snooze=time.time() + .5); await asyncio.sleep(.05); k = len(reqs); await asyncio.sleep(.35); s.assertEqual(len(reqs), k)
        async def main():
            f = asyncio.ensure_future(freeze(8)); await a.download(m, path, r.meter("download", len(data))); await f
            s.assertEqual((path.read_bytes() == data, len(reqs)), (True, 31)); reqs.clear()
            f = asyncio.ensure_future(freeze(8))
            with s.assertRaises(Paused): await a.upload(path, "n", r.meter("upload", len(data)))
            await f; await r.hold(); h = await a.upload(path, "n", r.meter("upload", len(data)))
            s.assertEqual(b"".join(parts[h.id][i] for i in range(31)), data)
        asyncio.run(main()); path.unlink()

    def test_snooze_ended_early_survives_restart_and_old_db(s):
        db = new(1); db.add_account(1, "a", 1); db.acc(1, snooze=time.time() + 99); s.assertTrue(new(1).snoozed(1)); db.recover(); s.assertTrue(db.snoozed(1))
        b = bot.Bot(lambda m, **k: {"message_id": 7}, db); s.assertIn("בהפסקה עד", bot.home(db)[0]); s.assertIn("snz:1", str(bot.home(db)[1]))
        b.press(1, 7, "snzs:1:90"); s.assertAlmostEqual(db.snoozed(1) - time.time(), 5400, delta=5); b.press(1, 7, "snzs:1:0"); s.assertFalse(db.snoozed(1))
        db.x("ALTER TABLE accounts DROP COLUMN snooze"); s.assertEqual(new(1).snoozed(1), 0); new(1).acc(1, snooze=5)

    def test_no_leftovers(s):
        import signal, subprocess
        class Slow(Fake):
            async def download(s, m, path, p): path.write_text("x" * 99); await asyncio.sleep(99)
        w, db = s.paced(); db.put("running", 1); db.add_account(1, "a", 0); r = Runner(db, 1, Slow(w, 1), T); db.add_files([(1, "a", 9)], 1)
        async def main():
            t = asyncio.ensure_future(r.run()); await asyncio.sleep(.2); s.assertEqual(len(list(C.TMP.iterdir())), 1)
            t.cancel(); await asyncio.gather(t, return_exceptions=True)
        asyncio.run(main()); s.assertEqual(list(C.TMP.iterdir()), []); s.assertEqual(db.stats()["pending"][0], 1)   # עצירה מסודרת
        db.x("UPDATE files SET status='working'"); db.x("DELETE FROM accounts"); (C.TMP / "77.part").write_text("x" * 999)   # קריסה
        p = subprocess.Popen([sys.executable, "-m", "app.worker"], cwd=str(pathlib.Path(__file__).parents[1]), env=dict(os.environ, API_HASH="x"))
        time.sleep(2.5); left = list(C.TMP.iterdir()); p.send_signal(signal.SIGTERM); p.wait(10)
        s.assertEqual(left, []); s.assertEqual(db.stats()["pending"][0], 1)

    def num_login(s, codes, phone="050-123 4567", pw=None, steps=None, exc=None, kind="App"):
        """חיבור עם מספר וקוד: הבוט האמיתי מול ה-worker האמיתי, עם טלגרם מדומה."""
        from app import worker
        from telethon import errors as te
        db = new(); calls, asked, chat = [], [], C.MANAGERS[0]
        def api(m, **kw): calls.append((m, kw)); return {"message_id": 100 + len(calls)}
        b = bot.Bot(api, db); b.started = 0
        class Cl:
            up = False
            def __init__(c, tmp): c.tmp = tmp; pathlib.Path(str(tmp) + ".session").write_text("k")
            async def connect(c): c.up = True
            async def disconnect(c): c.up = False
            def is_connected(c): return c.up
            async def send_code_request(c, p):
                asked.append(p)
                if exc: raise exc
                return NS(type=type("SentCodeType" + kind, (), {"length": 5})(), phone_code_hash="h")
            async def sign_in(c, p=None, code=None, phone_code_hash=None, password=None):
                if password is not None:
                    if password != pw: raise te.PasswordHashInvalidError(None)
                    return 1
                asked.append(code); assert phone_code_hash == "h"
                if code != "12305": raise te.PhoneCodeInvalidError(None)
                if pw: raise te.SessionPasswordNeededError(None)
            async def get_me(c): return NS(id=77, first_name="דני", last_name=None, premium=True)
        def msg(t, **k): b.update({"message": dict({"message_id": 9, "from": {"id": chat}, "chat": {"id": chat, "type": "private"}, "text": t}, **k)})
        def press(d, mid=7): b.update({"callback_query": {"id": "1", "from": {"id": chat}, "data": d, "message": {"message_id": mid, "chat": {"id": chat}}}})
        st = lambda: db.one("SELECT * FROM logins ORDER BY id DESC")
        old, worker.new_client = worker.new_client, Cl
        async def main():
            press("add"); s.assertIn("add:num", str(calls)); press("add:num"); s.assertIn("request_contact", str(calls[-2:]))
            msg("שלום"); s.assertEqual(st()["status"], "phone")
            msg(None, contact={"phone_number": "972501234567"}) if phone is None else msg(phone)
            s.assertEqual(st()["status"], "new"); id = st()["id"]; t = asyncio.ensure_future(worker.login(db, id))
            async def until(*w):
                for _ in range(400):
                    if st()["status"] in w or t.done(): break
                    await asyncio.sleep(.01)
                b.tick(); return st()["status"]
            for c in codes:
                if await until("code") != "code": break
                if c == "cancel": press("cancel:%d" % id); break
                if " " in c: msg(c)
                else:
                    for d in c: press("dg:%d:%s" % (id, d))
                s.assertEqual(st()["status"], "checking"); await until("code", "password", "done", "failed")
            for p in steps or []: await until("password"); msg(p); await until("nothing") if p != pw else None
            await asyncio.wait_for(t, 10); b.tick()
        try: asyncio.run(main())
        finally: worker.new_client = old
        s.assertEqual(list(C.SECRET.iterdir()), []); s.assertEqual([f.name for f in C.SESSIONS.glob("login-*")], [])
        text = " | ".join(str(k.get("text")) for _, k in calls); s.assertNotIn("12305", text); s.assertNotIn("12305", str([tuple(r) for r in db.all("SELECT * FROM logins")]))
        return st(), asked, text, db

    def test_login_buttons(s):
        l, asked, text, db = s.num_login(["1239x05"]); s.assertEqual((l["status"], asked), ("done", ["+972501234567", "12305"]))
        s.assertEqual(db.one("SELECT premium FROM accounts WHERE id=77")["premium"], 1); s.assertTrue((C.SESSIONS / "77.session").exists())
        s.assertIn("בצ׳אט Telegram", text); s.assertIn("● ● ○ ○ ○", text)

    def test_login_spaces_contact_and_2fa(s):
        l, asked, text, db = s.num_login(["1 2 3 0 5"], phone=None, pw="סוד 1", steps=["סוד 1"]); s.assertEqual(l["status"], "done"); s.assertNotIn("סוד 1", text)

    def test_login_wrong_code_then_right(s):
        l, asked, text, db = s.num_login(["99999", "12305"]); s.assertEqual(l["status"], "done"); s.assertIn("הקוד שגוי", text)

    def test_login_failures(s):
        from telethon import errors as te
        l, asked, text, _ = s.num_login(["11111", "22222", "33333"]); s.assertEqual((l["status"], len(asked)), ("failed", 4)); s.assertIn("שלוש פעמים", l["info"])
        for kw, want in ((dict(exc=te.PhoneNumberInvalidError(None)), "לא תקין"), (dict(exc=te.FloodWaitError(None, 600)), "11 דקות"), (dict(kind="SetUpEmailRequired"), "QR")):
            s.setUp(); l = s.num_login(["12305"], **kw)[0]; s.assertEqual(l["status"], "failed"); s.assertIn(want, l["info"])
        s.setUp(); s.assertEqual(s.num_login(["cancel"])[0]["status"], "cancelled")

    def test_phone_numbers(s):
        for t, w in (("0501234567", "+972501234567"), ("+972 50-123-4567", "+972501234567"), ("00972501234567", "+972501234567"), ("+1 (212) 555 0100", "+12125550100"), ("972501234567", "+972501234567"), ("123", None), ("שלום", None)): s.assertEqual(bot.phone(t), w)

    def test_bot(s):
        db = new(); calls = []
        def api(m, **kw): calls.append((m, kw)); return {"message_id": 7}
        b = bot.Bot(api, db); b.started = 0; me = C.MANAGERS[3]
        db.put("running", 1); db.put("heartbeat", time.time())
        db.add_account(5, "<x>&", 1); db.acc(5, state="working", phase="download", pos=5, total=10, speed=2e6, msg_id=3, file="<b>.mkv")
        db.add_files([(3, "<b>.mkv", 10), (4, "z", 10)], 4); db.x("UPDATE files SET status='failed',error='e' WHERE msg_id=4")
        msg = lambda u, t: {"message": {"message_id": 9, "from": {"id": u}, "chat": {"id": u, "type": "private"}, "text": t}}
        cb = lambda u, d: {"callback_query": {"id": "1", "from": {"id": u}, "data": d, "message": {"message_id": 7, "chat": {"id": u}}}}
        b.update(msg(1, "/start")); s.assertIn("פרטי", calls[-1][1]["text"])
        b.update(cb(1, "stop2")); s.assertTrue(db.running)
        b.update(msg(me, "/start"))
        for d in "home where accs add acc:5 errs set pace set lim:small:-5 lim:small:5 lim:big:1 lim:big:-1 order set retry pause:5 resume:5 rm:5 snz:5 snzs:5:20 snzs:5:0 snz:404 acc:404 ex ex:0 ex:1 exs:0:3 exs:1:1 ex:9 cap:5:1 cap:5:-1 cap:5:0 stop home".split():
            b.update(cb(me, d)); s.assertTrue(db.running, d); b.tick()
        s.assertTrue(all("<x>" not in k.get("text", "") for _, k in calls))
        for _, k in calls:
            for row in k.get("reply_markup", {}).get("inline_keyboard", []):
                for x in row: s.assertLess(len(x.get("callback_data", "")), 64)
        s.assertIn("⬇️ מוריד 50%", bot.home(db)[0]); s.assertIn("&lt;b&gt;.mkv", bot.home(db)[0])
        b.update(cb(me, "stop2")); s.assertFalse(db.running)
        b.update(cb(me, "add:qr")); db.x("UPDATE logins SET status='password'"); b.tick()
        b.update(msg(me, "pw123")); l = db.one("SELECT id FROM logins")["id"]
        s.assertEqual((C.SECRET / str(l)).read_text(), "pw123"); s.assertIn("deleteMessage", [c[0] for c in calls])
        db.x("UPDATE logins SET status='done',info='דני'"); b.tick()
        db.event("hi"); b.tick(); s.assertEqual(sum(k.get("text") == "hi" for _, k in calls), 4)


    def test_press_answers_while_telegram_is_stuck(s):
        """רענון רקע שנתקע בטלגרם לא מעכב לחיצות, ולא דורס את המסך שנלחץ."""
        db = new(); calls = []; go = threading.Event(); inside = threading.Event()
        def api(m, _bg=False, **kw):
            if _bg: inside.set(); go.wait(5)
            calls.append((m, kw)); return {"message_id": 7}
        b = bot.Bot(api, db); b.started = 0; me = C.MANAGERS[0]
        b.show(me, None, "home"); db.add_files([(1, "a", 5)], 1)
        t = threading.Thread(target=b.tick); t.start(); s.assertTrue(inside.wait(2)); at = time.time()
        b.update({"callback_query": {"id": "1", "from": {"id": me}, "data": "set", "message": {"message_id": 7, "chat": {"id": me}}}})
        s.assertLess(time.time() - at, .5); s.assertEqual([c[0] for c in calls[-2:]], ["answerCallbackQuery", "editMessageText"])
        go.set(); t.join(5); s.assertIn("קצב", calls[-1][1]["text"]); s.assertEqual(calls[-1][1]["message_id"], 7)

    def test_remains(s):
        db = new(1); G = 1024 ** 3
        db.add_files([(i, "s", G) for i in range(1, 91)] + [(i, "b", 3 * G) for i in range(100, 125)], 200)
        for i in range(1, 6): db.x("UPDATE files SET status='done',dst_id=?,done_at=? WHERE msg_id=?", i, time.time(), i)
        x = bot.home(db)[0]
        s.assertIn("⭐ פרימיום (מעל 2GB): <b>25</b> קבצים (75.0 GB)", x); s.assertIn("היום עלו 0 מתוך 10, עוד 10 היום · עוד כ-3 ימים", x)
        s.assertIn("📄 רגילים: <b>85</b> קבצים (85.0 GB)", x); s.assertIn("היום עלו 5 מתוך 40, עוד 35 היום · עוד כ-3 ימים", x)
        db.x("UPDATE files SET status='done' WHERE size>?", C.LIMIT); s.assertIn("⭐ פרימיום (מעל 2GB): <b>הכול עלה</b>", bot.home(db)[0])

    def test_api_connection(s):
        """חיבור אחד לכמה הודעות, חיבור שנסגר מתחדש, והאטה מטלגרם עוצרת רק רענוני רקע."""
        import http.server, json as J
        conns, hits, slow = [], [], []
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def setup(h): super().setup(); conns.append(1)
            def log_message(h, *a): pass
            def do_POST(h):
                h.rfile.read(int(h.headers["Content-Length"])); m = h.path.split("/")[-1]; hits.append(m)
                code, d = (429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 1}}) if slow and slow.pop() else (200, {"ok": True, "result": m})
                r = J.dumps(d).encode(); h.send_response(code); h.send_header("Content-Length", str(len(r))); h.end_headers(); h.wfile.write(r)
                if m == "bye": h.close_connection = True
        w = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=w.serve_forever, daemon=True).start()
        old, C.BOT_API = C.BOT_API, "http://127.0.0.1:%d" % w.server_port
        try: a = bot.Api("T")
        finally: C.BOT_API = old
        s.assertEqual([a("x"), a("y"), a("z")], ["x", "y", "z"]); s.assertEqual(len(conns), 1)
        a("bye"); time.sleep(.1); s.assertEqual(a("again"), "again"); s.assertEqual((len(conns), hits.count("again")), (2, 1))
        slow.append(1); s.assertEqual(a("press"), "press"); s.assertEqual(hits.count("press"), 2)
        n = len(hits); s.assertIsNone(a("editMessageText", _bg=True)); s.assertEqual(len(hits), n); s.assertEqual(a("press2"), "press2")
        w.shutdown(); w.server_close()

    def test_ipv4_first(s):
        import socket
        seen = []; real = socket.getaddrinfo, socket.socket.connect
        c = bot.Conn("example.test", timeout=5)
        socket.getaddrinfo = lambda *a, **k: [(socket.AF_INET6, 1, 6, "", ("::1", 1, 0, 0)), (socket.AF_INET, 1, 6, "", ("127.0.0.1", 1))]
        try: s.assertRaises(bot.NoConnect, c.connect)
        finally: socket.getaddrinfo = real[0]
        s.assertEqual([a[0] for a in sorted([(socket.AF_INET6,), (socket.AF_INET,)], key=lambda a: a[0] != socket.AF_INET)][0], socket.AF_INET)

    def test_soft_writes(s):
        db = new(); db.add_account(5, "a", 0); db.acc(5, pos=3, speed=1.5); db.beat()
        s.assertEqual(db.one("PRAGMA synchronous")[0], 2); s.assertEqual(db.one("SELECT pos FROM accounts")["pos"], 3)
        with db.tx(): db.acc(5, pos=4)
        s.assertEqual(db.one("PRAGMA synchronous")[0], 2); s.assertGreater(float(db.get("heartbeat")), time.time() - 5)

if __name__ == "__main__": unittest.main()
