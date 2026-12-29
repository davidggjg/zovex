#!/usr/bin/env python3
# בדיקות ל-zv_autopost.py מול טלגרם מדומה. צריך kurigram ו-fastapi: python3 test_autopost.py
import asyncio, datetime as dt, logging, pathlib, sys, tempfile, time, types
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import zv_autopost as z
from fastapi import FastAPI, HTTPException
from pyrogram import enums
from pyrogram.errors import ChatWriteForbidden, FloodWait
from pyrogram.types import Message

ME, SENDER, OTHER, CH, LINK = 111, 222, 333, -1001234567890, "https://t.me/example"
TPL = "סדרה - עונה 13 פרק 18\n\nמוקדש למישהי❤️\nאיכות: 1080p WEB-DL H.264"
NS = types.SimpleNamespace


def msg(i, cap, sender=SENDER, chat=SENDER, out=False, age=0, kind="video", mime="video/mp4"):
    m = NS(id=i, caption=cap, outgoing=out, from_user=NS(id=sender), chat=NS(id=chat), caption_entities=["E"],
           date=dt.datetime.fromtimestamp(time.time() - age), video=NS() if kind == "video" else None,
           document=NS(mime_type=mime) if kind == "doc" else None)

    async def copy(chat_id, **k):
        if C.fail:
            raise C.fail
        C.sent.append((i, chat_id, k)); return NS(id=900 + i)
    m.copy = copy
    return m


class C:
    msgs, sent, fail, asked = [], [], None, []
    async def resolve_peer(self, p): return NS(user_id=SENDER)
    async def get_dialogs(self, limit=0):
        for x in (): yield x
    async def get_chat_history(self, chat, limit=0):
        C.asked.append(chat)                       # get_chat_history מתוחם לצ'אט אחד
        for m in sorted(C.msgs, key=lambda m: -m.id):
            if m.chat.id == chat: yield m


def req(**k):
    base = dict(password="p", action="save", on=True, account=str(ME), sender=str(SENDER), sender_user="@u", channel=str(CH), link=LINK, template=TPL)
    return z.Req(**{**base, **k})


async def main():
    ok = lambda c: z.matches(TPL, LINK, c)
    assert ok(TPL) and ok(TPL.replace("18", "7").replace("1080", "720").replace("❤️", "❤"))
    assert ok("\u200f" + TPL.replace(" - ", "  –  ") + "\n") and ok(TPL + "\n" + LINK)
    for bad in ("", "מה נשמע", TPL + "\nאל תגלה לאף אחד", "היי\n" + TPL, TPL.replace("עונה 13 ", ""), TPL.split("\n")[0]):
        assert not ok(bad), bad
    assert z.matches("סדרה טובה פרק 1*", LINK, "סדרה טובה פרק 20 ואחרון")
    assert z.matches("", LINK, "כל דבר") and z.matches("", LINK, "")         # תבנית ריקה = הכול עובר
    assert z.with_link("", LINK) == LINK                                      # כיתוב ריק -> רק הקישור
    assert z.with_link(TPL, LINK) == TPL + "\n\n" + LINK and z.with_link(TPL + "\n" + LINK, LINK).count(LINK) == 1

    d = pathlib.Path(tempfile.mkdtemp())
    pool = [{"kind": "bot", "uid": 5, "client": None}, {"kind": "user", "uid": 0, "who": "@a", "client": C()}]
    async def get_me(self): return NS(id=ME)
    C.get_me = get_me
    def check(r, p):
        if p != "p": raise HTTPException(401)
    g = {"api": FastAPI(), "log": logging.getLogger("t"), "DATA_DIR": d, "_stream_bots": pool, "check_panel_password": check}
    z.setup(g)
    for k in (dict(password="x"), dict(template="שלום"), dict(sender="-5"), dict(channel="55"), dict(link="javascript:x"), dict(account="")):
        try: await z._panel(req(**k), None); raise SystemExit("התקבל: %s" % k)
        except HTTPException: pass
    old = msg(1, TPL, age=60)
    await z._panel(req(), None)
    z._cfg["since"] -= 5
    C.msgs = [old, msg(2, TPL), msg(3, "וידאו פרטי"), msg(4, TPL, out=True), msg(6, TPL, chat=OTHER),
              msg(7, None), msg(8, TPL, kind="doc", mime="application/pdf"), msg(9, TPL.replace("18", "19"), kind="doc", mime="video/x-matroska")]
    await z._tick(); await z._tick()
    assert [(s[0], s[1]) for s in C.sent] == [(2, CH), (9, CH)], C.sent          # פעם אחת, לפי הסדר, רק התואמים
    assert C.sent[0][2]["caption"] == TPL + "\n\n" + LINK and C.sent[0][2]["caption_entities"] == ["E"]
    assert z._st["nomatch"] == 2
    assert all(a == SENDER for a in C.asked)   # נקרא רק הצ'אט עם השולח, לא שום צ'אט אחר
    r = await z._panel(req(action="recent"), None)
    # כעת מוצגים כל הסרטונים עם הכיתוב שלהם (אישור ידני), תואמים ולא-תואמים כאחד
    assert len(r["recent"]) >= 2 and all("text" in v and "ok" in v for v in r["recent"])
    assert any(v["ok"] for v in r["recent"]) and any(not v["ok"] for v in r["recent"])
    # הפעלה מחדש: לא שולח שוב
    z._items.clear(); z._load(); await z._tick(); assert len(C.sent) == 2
    # סירוב: נרשם, לא מנסה כל דקה, ומנסה שוב אחרי 10 דקות
    C.msgs = [msg(20, TPL)]; C.fail = ChatWriteForbidden()
    await z._tick(); assert z._items["222:20"]["s"] == "fail" and z._st["error"]
    C.fail = None; await z._tick(); assert len(C.sent) == 2 and z._st["error"]
    z._items["222:20"]["t"] -= 700; await z._tick(); assert C.sent[-1][0] == 20 and not z._st["error"]
    # תקלה לא ברורה באמצע: לא שולח שוב לבד
    C.msgs = [msg(21, TPL)]; C.fail = TimeoutError(); await z._tick(); C.fail = None; await z._tick()
    assert z._items["222:21"]["s"] == "sending" and C.sent[-1][0] == 20
    C.msgs = [msg(22, TPL)]; C.fail = FloodWait(30)
    try: await z._tick(); raise SystemExit("FloodWait נבלע")
    except FloodWait: C.fail = None
    # אישור ידני עובד על כל וידאו (תואם או לא), וגם כשהאוטומט כבוי
    (d / "autopost.off").touch(); assert not z._active(); (d / "autopost.off").unlink()
    C.msgs = [msg(30, "וידאו כלשהו"), msg(31, TPL)]
    await z._panel(req(action="send", id=30), None); assert C.sent[-1][0] == 30
    await z._panel(req(action="send", id=31), None); assert C.sent[-1][0] == 31
    try: await z._panel(req(action="send", id=999), None); raise SystemExit("שלח וידאו לא קיים")
    except HTTPException: pass
    assert (d / "autopost.json").stat().st_mode & 0o777 == 0o600
    # החתימות בספרייה האמיתית
    import inspect
    assert {"caption", "parse_mode", "caption_entities"} <= set(inspect.signature(Message.copy).parameters)
    assert {"chat_id", "limit"} <= set(inspect.signature(__import__("pyrogram").Client.get_chat_history).parameters)
    print("✅ הכול עבר")

real = asyncio.sleep
asyncio.sleep = lambda s, *a: real(0)
asyncio.run(main())
