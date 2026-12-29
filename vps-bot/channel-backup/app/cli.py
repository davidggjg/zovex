"""פקודות שרת: selftest, checkbot, login"""
import asyncio
import getpass
import inspect
import sys
import time

from . import config as C


def selftest():
    """מוודא שגרסת Telethon שהותקנה תומכת בכל מה שהקוד משתמש בו."""
    import segno  # noqa: F401
    import telethon
    from telethon import TelegramClient as T, errors, functions as f, types as t
    from . import bot, tg, worker  # noqa: F401
    need = [(T.__init__, ["receive_updates", "flood_sleep_threshold"]),
            (T.iter_download, ["offset", "limit", "chunk_size", "request_size", "file_size"]),
            (T.iter_messages, ["reverse", "min_id", "ids"]), (T.download_media, ["thumb"]),
            (T.upload_file, ["file_name"]), (T.qr_login, []),
            (f.messages.SendMediaRequest.__init__, ["peer", "media", "message", "random_id", "entities"]),
            (f.upload.SaveBigFilePartRequest.__init__, ["file_id", "file_part", "file_total_parts", "bytes"]),
            (t.InputMediaUploadedDocument.__init__, ["thumb", "force_file", "nosound_video", "video_cover", "spoiler", "video_timestamp"])]
    for fn, args in need:
        have = inspect.signature(fn).parameters
        for a in args:
            assert a in have, "%s חסר ב-%s" % (a, fn.__qualname__)
    for e in ("UnauthorizedError AuthKeyError ForbiddenError ServerError TimedOutError FloodWaitError "
              "ChannelPrivateError ChatAdminRequiredError UserBannedInChannelError ChannelInvalidError "
              "FileReferenceExpiredError FileReferenceInvalidError MediaCaptionTooLongError RandomIdDuplicateError "
              "SessionPasswordNeededError PasswordHashInvalidError").split():
        getattr(errors, e)
    print("בדיקה עצמית תקינה, Telethon", telethon.__version__)


def checkbot():
    from .bot import Api
    me = Api(C.BOT_TOKEN)("getMe")
    if not me:
        sys.exit("הטוקן לא תקין, או שאין לשרת גישה לטלגרם")
    print("הבוט: https://t.me/" + me["username"])


async def checkapi():
    from telethon import TelegramClient, errors
    from telethon.sessions import MemorySession
    c = TelegramClient(MemorySession(), C.API_ID, C.API_HASH)
    await c.connect()
    try:
        await c.qr_login()
    except errors.ApiIdInvalidError:
        sys.exit("ה-API ID וה-API HASH לא מתאימים זה לזה")
    finally:
        await c.disconnect()
    print("API תקין")


def speed():
    """מה מאט את הבוט: רשת, IPv6, בסיס הנתונים או עומס."""
    import os
    import socket
    from .bot import Api
    from .db import DB
    if not C.BOT_TOKEN:
        sys.exit("חסר טוקן")
    print("בדיקת מהירות:")
    for fam, title in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6")):
        t = time.time()
        try:
            a = socket.getaddrinfo("api.telegram.org", 443, fam, socket.SOCK_STREAM)[0]
            with socket.socket(*a[:3]) as s:
                s.settimeout(8)
                s.connect(a[4])
            print("  חיבור לטלגרם ב-%s: %.2f שניות" % (title, time.time() - t))
        except OSError as e:
            print("  חיבור לטלגרם ב-%s: ❌ נכשל אחרי %.1f שניות" % (title, time.time() - t))
    api, ts = Api(C.BOT_TOKEN), []
    for _ in range(4):
        t = time.time()
        ok = api("getMe")
        ts.append("%.2f" % (time.time() - t) if ok else "❌")
    print("  תשובה מטלגרם: %s שניות" % " · ".join(ts))
    db = DB(C.DB_PATH, light=True)
    t = time.time()
    db.put("speedtest", 1)
    print("  כתיבה לבסיס הנתונים: %.2f שניות" % (time.time() - t))
    print("  עומס בשרת: %.1f על %d ליבות" % (os.getloadavg()[0], os.cpu_count()))


def limit():
    """limit ID כמות [...]: מכסה יומית לחשבון, 0 = בלי. במקום ID אפשר big או small: המכסה הכללית."""
    from .db import DB
    a = sys.argv[2:]
    if not a or len(a) % 2 or not all(x.isdigit() for x in a[1::2]) \
            or not all(x.isdigit() or x in ("big", "small") for x in a[::2]):
        sys.exit("שימוש: limit ID כמות [ID כמות ...]")
    db = DB(C.DB_PATH)
    for id, n in zip(a[::2], map(int, a[1::2])):
        if not id.isdigit():
            n = max(1, min(20 if id == "big" else 80, n))
            db.put(id + "_day", n)
            print("✅ %s ביחד: %d ביום" % ("גדולים" if id == "big" else "רגילים", n))
            continue
        id = int(id)
        r = db.one("SELECT name FROM accounts WHERE id=?", id)
        if not r:
            print("⚠️ %d עוד לא מחובר, לא הוגדר" % id)
            continue
        db.acc(id, day_max=min(40, n))
        print("✅ %s: %s" % (r["name"], "%d ביום" % min(40, n) if n else "בלי מכסה"))


async def login():
    """התחברות עם קוד, למי שאין לו מסך שני לסריקת QR. הקוד מוקלד בשרת ולא בצ'אט."""
    from .db import DB
    from .tg import new_client
    from .worker import save_session
    C.make_dirs()
    tmp = C.SESSIONS / ("cli-%d" % time.time())
    client = new_client(tmp)
    ok = False
    try:
        await client.start(phone=lambda: input("מספר טלפון עם קידומת, למשל +972...: ").strip(),
                           code_callback=lambda: input("הקוד שקיבלת בטלגרם: ").strip(),
                           password=lambda: getpass.getpass("סיסמת אימות דו-שלבי: "))
        me = await client.get_me()
        db = DB(C.DB_PATH)
        old = db.one("SELECT state FROM accounts WHERE id=?", me.id)
        if old and old["state"] != "loggedout":
            await client.log_out()
            print("החשבון הזה כבר מחובר")
            return
        await client.disconnect()
        save_session(tmp, me.id)
        ok = True
        name = " ".join(filter(None, [me.first_name, me.last_name])) or str(me.id)
        db.add_account(me.id, name, me.premium)
        print("✅ %s חובר ומצטרף לעבודה" % name)
    finally:
        if client.is_connected():
            await client.disconnect()
        if not ok:
            for f in C.SESSIONS.glob(tmp.name + ".session*"):
                f.unlink()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "login":
        asyncio.run(login())
    elif cmd == "checkapi":
        asyncio.run(checkapi())
    elif cmd in ("selftest", "checkbot", "limit", "speed"):
        globals()[cmd]()
    else:
        sys.exit("שימוש: login | limit | speed | selftest | checkbot | checkapi")
