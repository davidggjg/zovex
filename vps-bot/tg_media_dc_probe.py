"""tg_media_dc_probe — בדיקה בלבד (לא כותב, לא נוגע ב-zovex-bot, בלי restart).

השאלה: האם ההורדות שלנו מ-DC4 עוברות בכתובת הרגילה, שטלגרם מגביל בה
upload.getFile לכמה MB/s לחשבון, במקום בכתובות ה-media שהאפליקציות הרשמיות
משתמשות בהן להורדות (gotd/td, דצמבר 2026: ‎~5MB/s מול 40–50MB/s).

הטלאי fix_dc_media_addr כיבה את ה-media של DC4 כי הכתובת הקבועה הישנה
149.154.164.250 לא ענתה. כאן לוקחים את הכתובות העדכניות מ-help.getConfig,
בודקים איזו עונה, ומודדים מהירות אמיתית של סרט מהערוץ בכל כתובת.

    python3 tg_media_dc_probe.py [שניות_לכל_מדידה=12] [chat_id:msg_id]
"""
import asyncio, os, random, re, socket, sys, time
from pathlib import Path

from pyrogram import Client, raw
from pyrogram.errors import FloodWait
from pyrogram.session import Session, Auth

DIR = Path(os.environ.get("ZOVEX_DIR", "/opt/zovex-bot"))
DATA = Path(os.environ.get("DATA_DIR", str(DIR / "data")))
MB = 1024 * 1024
INFLIGHT = 4          # בקשות במקביל על החיבור, כמו בברירת המחדל של gotd


def _tokens():
    f = DIR / "stream_bots.txt"
    toks = [t.strip() for t in f.read_text().splitlines() if t.strip()] if f.exists() else []
    toks = [t for t in toks if re.match(r"^\d{5,}:[A-Za-z0-9_-]{20,}$", t)]
    if os.environ.get("BOT_TOKEN"):
        toks.append(os.environ["BOT_TOKEN"])
    return toks


def _pairs():
    try:
        txt = (DATA / "content.json").read_text(encoding="utf-8")
        found = list(dict.fromkeys(
            (int(c), int(m)) for c, m in re.findall(r"/stream/(-100\d+)/(\d+)", txt)))
    except Exception as e:
        sys.exit(f"❌ content.json: {e}")
    random.shuffle(found)
    return found[:60]


def _tcp(ip, port, t=4.0):
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM); s.settimeout(t)
    t0 = time.monotonic()
    try:
        s.connect((ip, port)); return f"✅ {1000 * (time.monotonic() - t0):.0f}ms"
    except Exception as e:
        return f"❌ {type(e).__name__}"
    finally:
        s.close()


async def _session(app, dc, ip, port, media):
    """חיבור לכתובת מסוימת עם הרשאה של הבוט (ייצוא/ייבוא אם זה לא ה-DC הביתי)."""
    test = await app.storage.test_mode()
    home = await app.storage.dc_id()
    if dc == home:
        key = await app.storage.auth_key()
    else:
        key = await Auth(app, dc, ip, port, test).create()
    s = Session(app, dc, ip, port, key, test, is_media=media)
    await asyncio.wait_for(s.start(), 20)
    if dc != home:
        ex = await app.invoke(raw.functions.auth.ExportAuthorization(dc_id=dc))
        await s.invoke(raw.functions.auth.ImportAuthorization(id=ex.id, bytes=ex.bytes))
    return s


async def _bench(s, doc, secs, inflight=INFLIGHT):
    """הורדה רציפה של 1MB חלקים, INFLIGHT במקביל, למשך secs. מחזיר MB/s ופרטים."""
    loc = raw.types.InputDocumentFileLocation(
        id=doc.id, access_hash=doc.access_hash, file_reference=doc.file_reference, thumb_size="")
    parts = max(1, doc.size // MB)
    nxt = random.randrange(0, max(1, parts - 400))
    got, lat, floods, errs = 0, [], 0, 0
    first = []
    end = time.monotonic() + secs

    async def worker():
        nonlocal nxt, got, floods, errs
        while time.monotonic() < end:
            i = nxt; nxt += 1
            t0 = time.monotonic()
            try:
                r = await asyncio.wait_for(s.invoke(raw.functions.upload.GetFile(
                    location=loc, offset=(i % parts) * MB, limit=MB, precise=False,
                    cdn_supported=False), retries=1, sleep_threshold=0), 30)
                got += len(r.bytes); lat.append(time.monotonic() - t0)
            except FloodWait as e:
                floods += 1; await asyncio.sleep(min(e.value, 5))
            except Exception as e:
                errs += 1; first.append(f"{type(e).__name__}: {e}"[:90]); await asyncio.sleep(0.5)

    t0 = time.monotonic()
    await asyncio.gather(*(worker() for _ in range(inflight)))
    dt = time.monotonic() - t0
    lat.sort()
    p = lambda q: f"{lat[min(len(lat) - 1, int(q * len(lat)))]:.2f}s" if lat else "-"
    return got / MB / dt, f"חציון {p(.5)} · 95% {p(.95)} · מקס {p(.999)} · FloodWait {floods} · שגיאות {errs}" + (f" ({first[0]})" if first else "")


async def main():
    secs = 12
    pick = None
    for a in sys.argv[1:]:
        if ":" in a:
            c, m = a.split(":", 1); pick = (int(c), int(m))
        elif a.isdigit():
            secs = int(a)
    toks = _tokens()
    if not toks:
        sys.exit("❌ לא נמצא טוקן בוט")
    app = Client("tgm_probe", api_id=int(os.environ["API_ID"]), api_hash=os.environ["API_HASH"],
                 bot_token=toks[0], in_memory=True, no_updates=True)
    await app.start()
    try:
        cfg = await app.invoke(raw.functions.help.GetConfig())
        print(f"DC ביתי של הבוט: {await app.storage.dc_id()}\n")
        print("══ כתובות DC מ-help.getConfig ══")
        opts = {}
        for o in cfg.dc_options:
            if o.cdn or o.id not in (1, 2, 3, 4, 5):
                continue
            kind = "media" if o.media_only else "רגילה"
            flags = ",".join(f for f in ("ipv6", "tcpo_only", "static", "this_port_only")
                             if getattr(o, f, False))
            r = _tcp(o.ip_address, o.port)
            print(f"  DC{o.id} {kind:6} {o.ip_address:>22}:{o.port:<5} {flags:18} {r}")
            if not o.ipv6 and r.startswith("✅"):
                opts.setdefault((o.id, bool(o.media_only)), []).append((o.ip_address, o.port))

        # סרט אמיתי מהערוץ, מ-DC4 אם יש
        doc = None
        for c, m in ([pick] if pick else _pairs()):
            try:
                msg = await app.invoke(raw.functions.channels.GetMessages(
                    channel=await app.resolve_peer(c), id=[raw.types.InputMessageID(id=m)]))
                d = getattr(getattr(msg.messages[0], "media", None), "document", None)
                if isinstance(d, raw.types.Document) and d.size > 300 * MB:
                    doc = d
                    if d.dc_id == 4 or pick:
                        break
            except Exception:
                continue
        if not doc:
            sys.exit("❌ לא נמצא סרט לבדיקה")
        dc = doc.dc_id
        print(f"\n══ מהירות הורדה · סרט {doc.size / MB:.0f}MB ב-DC{dc} · {secs}ש לכל כתובת · {INFLIGHT} במקביל ══")
        targets = [("רגילה", ip, pt, False) for ip, pt in opts.get((dc, False), [])[:1]]
        targets += [("media", ip, pt, True) for ip, pt in opts.get((dc, True), [])[:3]]
        if not any(t[3] for t in targets):
            print("  ⚠ אין כתובת media עונה ל-DC הזה — אין מה להשוות")
        if os.environ.get("IDLE"):
            # [idle] חיבור שלא מוריד כלום — האם הוא מתנתק לבד (null packet) כל ~10ש?
            import logging
            class _Nul(logging.Handler):
                n = 0
                def emit(self, r):
                    if "null packet" in r.getMessage() or "Restarting session" in r.getMessage():
                        _Nul.n += 1
            logging.getLogger().addHandler(_Nul()); logging.getLogger().setLevel(logging.INFO)
            idle = int(os.environ.get("IDLE") or 45)
            combos = [("כמו בשרת: media על הכתובת הרגילה", "149.154.167.91", 443, True),
                      ("חיבור רגיל", "149.154.167.91", 443, False)]
            combos += [("media על כתובת media", ip, pt, True) for ip, pt in opts.get((dc, True), [])[:1]]
            print(f"══ חיבור פתוח בלי הורדות · {idle}ש לכל אחד ══")
            for label, ip, pt, media in combos:
                try:
                    s = await _session(app, dc, ip, pt, media)
                except Exception as e:
                    print(f"  {label:34} ❌ {type(e).__name__} {e}"[:150]); continue
                _Nul.n = 0
                await asyncio.sleep(idle)
                n = _Nul.n
                await s.stop()
                print(f"  {label:34} {ip:>16}  ניתוקים: {n}")
            targets = []
        if os.environ.get("ADDRS"):
            # [addrs] הכתובת הישנה שבקוד (167.91) מול מה שטלגרם נותן היום — כולל ספירת ניתוקים
            import logging
            class _Cnt(logging.Handler):
                n = 0
                def emit(self, r):
                    m = r.getMessage()
                    if "null packet" in m or "Restarting session" in m or "Session stopped" in m:
                        _Cnt.n += 1
            logging.getLogger().addHandler(_Cnt()); logging.getLogger().setLevel(logging.INFO)
            combos = [("ישנה בקוד (כמו היום)", "149.154.167.91", 443, True),
                      ("ישנה, חיבור רגיל", "149.154.167.91", 443, False)]
            combos += [("עדכנית רגילה", ip, pt, False) for ip, pt in opts.get((dc, False), [])[:1]]
            combos += [("עדכנית media", ip, pt, True) for ip, pt in opts.get((dc, True), [])[:1]]
            print(f"══ כתובות · {secs}ש לכל אחת · 2 במקביל ══")
            for label, ip, pt, media in combos:
                _Cnt.n = 0
                try:
                    s = await _session(app, dc, ip, pt, media)
                    mbps, info = await _bench(s, doc, secs, 2)
                    await s.stop()
                    print(f"  {label:22} {ip:>16} media={int(media)}  {mbps:5.1f} MB/s · ניתוקים {_Cnt.n:3} · {info}")
                except Exception as e:
                    print(f"  {label:22} {ip:>16} media={int(media)}  ❌ {type(e).__name__} {e}"[:160])
                await asyncio.sleep(5)
            targets = []
        sweep = [int(x) for x in os.environ.get("SWEEP", "").split(",") if x.strip()]
        if sweep:
            # אותו בוט, אותה כתובת רגילה, כמה בקשות במקביל — איפה טלגרם מתחיל להגביל
            ip, pt = opts[(dc, False)][0]
            s = await _session(app, dc, ip, pt, False)
            print(f"══ כמה בקשות במקביל לבוט אחד · {secs}ש לכל שלב ══")
            for k in sweep:
                mbps, info = await _bench(s, doc, secs, k)
                print(f"  {k} במקביל: {mbps:5.1f} MB/s   {info}")
                await asyncio.sleep(8)
            await s.stop()
            targets = []
        for name, ip, pt, media in targets:
            try:
                s = await _session(app, dc, ip, pt, media)
            except Exception as e:
                print(f"  {name:6} {ip}:{pt}  ❌ חיבור נכשל: {type(e).__name__} {e}"[:150]); continue
            try:
                mbps, info = await _bench(s, doc, secs)
                print(f"  {name:6} {ip:>16}:{pt:<4}  {mbps:6.1f} MB/s   {info}")
            except Exception as e:
                print(f"  {name:6} {ip}:{pt}  ❌ {type(e).__name__} {e}"[:150])
            finally:
                try:
                    await s.stop()
                except Exception:
                    pass
        print("\nהשוואה: וידאו 1080p צריך ~1MB/s לצופה. כתובת media מהירה פי כמה = יותר צופים לכל בוט ופחות תקיעות.")
    finally:
        await app.stop()


asyncio.run(main())
