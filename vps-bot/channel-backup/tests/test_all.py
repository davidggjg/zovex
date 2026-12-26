import asyncio, collections, os, pathlib, random, sys, tempfile, time, unittest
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
        C.SMALL_GAP = C.BIG_GAP = C.BIG_BREAK = (gap, gap)
        return w, new(1)

    def test_quota_rotation_and_premium(s):
        w, db = s.paced(); db.put("running", 1); s.go(w, db, 6, ids=(1, 2, 3, 100), until_done=False)
        sm = [i for i, n in w.who if n[0] == "s"]; bg = [i for i, n in w.who if n[0] == "B"]
        s.assertEqual((len(sm), len(bg)), (40, 10)); s.assertEqual(set(bg), {100}); s.assertNotIn(100, sm)
        first = sm.index(1); s.assertTrue(all(sm[k] == sm[k + 3] for k in range(5, len(sm) - 3)), sm)
        s.assertEqual(sorted(collections.Counter(sm).values()), [13, 13, 14])
        self_why = {a["id"]: a["detail"] for a in db.all("SELECT * FROM accounts")}
        s.assertEqual(set(self_why.values()), {"המכסה להיום הושלמה"}); s.assertIn("40/40", bot.home(db)[0]); s.assertIn("10/10", bot.home(db)[0])
        db.recover(); s.go(w, db, .5, ids=(1, 2, 3, 100), until_done=False); s.assertEqual(len(w.who), 50)   # הפעלה מחדש לא מאפסת
        db.x("UPDATE files SET done_at=done_at-86400"); s.go(w, db, 6, ids=(1, 2, 3, 100)); s.assertEqual(db.stats()["done"][0], 72)   # למחרת

    def test_dead_account_is_skipped(s):
        w, db = s.paced(small=20, big=0); db.put("running", 1); db.add_account(2, "x", 0); db.acc(2, state="loggedout")
        s.go(w, db, 6, ids=(1, 3)); s.assertEqual({i for i, n in w.who if n[0] == "s"}, {1, 3})
        s.assertEqual(sum(n[0] == "s" for _, n in w.who), 17)

    def test_batches_and_gaps(s):
        w, db = s.paced(); C.SMALL_GAP, C.BIG_GAP, C.BIG_BREAK = (720, 1680), (600, 1200), (16200, 19800)
        db.add_files([(i, "b", C.LIMIT + 1) for i in range(1, 9)] + [(50, "s", 5), (51, "s", 5)], 99); got = []
        for _ in range(4):
            r = db.claim(100, C.LIMIT_PREMIUM, True); s.assertIsNotNone(r); s.assertIsNone(db.claim(100, C.LIMIT_PREMIUM, True))
            db.done(r["msg_id"], None); db.rest(r["size"]); got.append(float(db.get("big_at")) - time.time())
            s.assertIsNone(db.claim(100, C.LIMIT_PREMIUM, True)); s.assertEqual(db.why[0], "הפסקה"); db.put("big_at", 0)
        s.assertTrue(all(590 < got[k] < 1201 for k in (0, 1, 3))); s.assertTrue(16190 < got[2] < 19801)
        r = db.claim(1, C.LIMIT); s.assertEqual(r["msg_id"], 50); db.done(50, None); db.rest(5); s.assertIsNone(db.claim(2, C.LIMIT))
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
        for d in "home where accs add acc:5 errs set pace set lim:small:-5 lim:small:5 lim:big:1 lim:big:-1 order set retry pause:5 resume:5 rm:5 snz:5 snzs:5:20 snzs:5:0 snz:404 acc:404 stop home".split():
            b.update(cb(me, d)); s.assertTrue(db.running, d); b.tick()
        s.assertTrue(all("<x>" not in k.get("text", "") for _, k in calls))
        for _, k in calls:
            for row in k.get("reply_markup", {}).get("inline_keyboard", []):
                for x in row: s.assertLess(len(x.get("callback_data", "")), 64)
        b.update(cb(me, "stop2")); s.assertFalse(db.running)
        b.update(cb(me, "add:qr")); db.x("UPDATE logins SET status='password'"); b.tick()
        b.update(msg(me, "pw123")); l = db.one("SELECT id FROM logins")["id"]
        s.assertEqual((C.SECRET / str(l)).read_text(), "pw123"); s.assertIn("deleteMessage", [c[0] for c in calls])
        db.x("UPDATE logins SET status='done',info='דני'"); b.tick()
        db.event("hi"); b.tick(); s.assertEqual(sum(k.get("text") == "hi" for _, k in calls), 4)


if __name__ == "__main__": unittest.main()
