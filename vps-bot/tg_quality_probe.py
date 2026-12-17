#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tg_quality_probe — בדיקה בלבד (לא כותב, לא נוגע ב-zovex-bot, לא דורש restart).

עונה על שתי שאלות לפני שבונים HLS רב-איכותי:
  1. האם לסרטים בערוץ שלנו יש alt_documents — הגרסאות שטלגרם מקודדת לבד
     (1080/720/480 ב-H.264/AV1) + פלייליסט HLS (application/x-mpegurl) לכל איכות.
  2. האם טלגרם מפנה אותנו ל-CDN כשמבקשים cdn_supported=True, וכמה מהר כל מקור.

מתחבר עם אחד מבוטי ה-pool ב-session זמני בזיכרון (לבוט מותר כמה sessions במקביל).
    python3 tg_quality_probe.py [מספר_סרטים=12] [chat_id:msg_id ...]
API_ID/API_HASH נלקחים מהסביבה (הסקריפט deploy מעביר אותם מהשירות הרץ).
"""
import asyncio, json, os, random, re, sys, time
from pathlib import Path

from pyrogram import Client, raw
from pyrogram.file_id import FileId, FileType

DIR = Path(os.environ.get("ZOVEX_DIR", "/opt/zovex-bot"))
DATA = Path(os.environ.get("DATA_DIR", str(DIR / "data")))
MB = 1024 * 1024


def _tokens():
    f = DIR / "stream_bots.txt"
    toks = [t.strip() for t in f.read_text().splitlines() if t.strip()] if f.exists() else []
    toks = [t for t in toks if re.match(r"^\d{5,}:[A-Za-z0-9_-]{20,}$", t)]
    if os.environ.get("BOT_TOKEN"):
        toks.append(os.environ["BOT_TOKEN"])
    return toks


def _samples(n):
    """זוגות (chat_id, msg_id) מתוך content.json — פיזור על כל הקטלוג."""
    found = []
    try:
        txt = (DATA / "content.json").read_text(encoding="utf-8")
        found = list(dict.fromkeys(
            (int(c), int(m)) for c, m in re.findall(r"/stream/(-100\d+)/(\d+)", txt)))
    except Exception as e:
        print("⚠ לא הצלחתי לקרוא content.json:", e)
    if len(found) <= n:
        return found
    newest = sorted(found, key=lambda x: x[1])[-max(1, n // 3):]
    rest = random.sample([x for x in found if x not in newest], n - len(newest))
    return newest + rest


def _vattr(doc):
    for a in doc.attributes or []:
        if isinstance(a, raw.types.DocumentAttributeVideo):
            return a
    return None


def _fname(doc):
    for a in doc.attributes or []:
        if isinstance(a, raw.types.DocumentAttributeFilename):
            return a.file_name
    return ""


def _desc(doc):
    v = _vattr(doc)
    s = f"{doc.mime_type:<24} {doc.size / MB:8.1f}MB"
    if v:
        s += f"  {v.w}x{v.h}  {getattr(v, 'video_codec', None) or '?':<5} {int(v.duration or 0) // 60}דק'"
    fn = _fname(doc)
    if fn:
        s += f"  [{fn[:40]}]"
    return s


def _loc(doc):
    return raw.types.InputDocumentFileLocation(
        id=doc.id, access_hash=doc.access_hash,
        file_reference=doc.file_reference, thumb_size="")


async def _timed_get(app, doc, offset, cdn):
    """בקשת 1MB אחת. מחזיר (סוג תשובה, שניות, בתים)."""
    sess = await app.get_session(doc.dc_id, is_media=True)
    t = time.monotonic()
    try:
        r = await asyncio.wait_for(sess.invoke(raw.functions.upload.GetFile(
            location=_loc(doc), offset=offset, limit=MB, precise=False,
            cdn_supported=cdn)), 30)
    except Exception as e:
        return f"שגיאה {type(e).__name__}: {e}"[:80], time.monotonic() - t, 0
    dt = time.monotonic() - t
    if isinstance(r, raw.types.upload.FileCdnRedirect):
        return f"CDN redirect → dc{r.dc_id}", dt, 0
    return "File", dt, len(getattr(r, "bytes", b"") or b"")


async def _download_small(app, doc):
    fid = FileId(file_type=FileType.DOCUMENT, dc_id=doc.dc_id, media_id=doc.id,
                 access_hash=doc.access_hash, file_reference=doc.file_reference).encode()
    buf = await app.download_media(fid, in_memory=True)
    return bytes(buf.getbuffer()) if buf else b""


async def main():
    n = 12
    pairs = []
    for a in sys.argv[1:]:
        if ":" in a:
            c, m = a.split(":", 1)
            pairs.append((int(c), int(m)))
        elif a.isdigit():
            n = int(a)
    pairs = pairs or _samples(n)
    if not pairs:
        sys.exit("❌ לא נמצאו סרטים לבדיקה")
    toks = _tokens()
    if not toks:
        sys.exit("❌ לא נמצא טוקן בוט")
    app = Client("tgq_probe", api_id=int(os.environ["API_ID"]), api_hash=os.environ["API_HASH"],
                 bot_token=toks[0], in_memory=True, no_updates=True)
    await app.start()
    report = {"checked": 0, "with_alt": 0, "with_hls": 0, "cdn": 0, "items": []}
    shown_playlist = False
    try:
        by_chat = {}
        for c, m in pairs:
            by_chat.setdefault(c, []).append(m)
        for chat, ids in by_chat.items():
            peer = await app.resolve_peer(chat)
            for i in range(0, len(ids), 50):
                r = await app.invoke(raw.functions.channels.GetMessages(
                    channel=peer, id=[raw.types.InputMessageID(id=x) for x in ids[i:i + 50]]))
                for msg in r.messages:
                    media = getattr(msg, "media", None)
                    doc = getattr(media, "document", None)
                    if not isinstance(doc, raw.types.Document):
                        continue
                    report["checked"] += 1
                    alts = [d for d in (getattr(media, "alt_documents", None) or [])
                            if isinstance(d, raw.types.Document)]
                    hls = [d for d in alts if d.mime_type == "application/x-mpegurl"]
                    vids = [d for d in alts if d.mime_type.startswith("video/")]
                    report["with_alt"] += bool(vids)
                    report["with_hls"] += bool(hls)
                    print(f"\n━━ {chat}/{msg.id}  dc{doc.dc_id}")
                    print("   מקור  :", _desc(doc))
                    for d in alts:
                        print("   חלופה:", _desc(d))
                    if not alts:
                        print("   (אין alt_documents)")
                    item = {"chat": chat, "msg": msg.id, "size": doc.size,
                            "alts": [{"mime": d.mime_type, "size": d.size, "name": _fname(d),
                                      "w": getattr(_vattr(d), "w", None),
                                      "h": getattr(_vattr(d), "h", None),
                                      "codec": getattr(_vattr(d), "video_codec", None)} for d in alts]}
                    # מהירות: אמצע הקובץ (לא חם במטמון) — רגיל מול cdn_supported
                    mid = (doc.size // 2) // MB * MB
                    for cdn in (False, True):
                        kind, dt, nb = await _timed_get(app, doc, mid, cdn)
                        if kind.startswith("CDN"):
                            report["cdn"] += 1
                        print(f"   GetFile cdn={'כן' if cdn else 'לא'}: {kind}  {dt:.2f}s  {nb // 1024}KB")
                        item[f"get_cdn_{cdn}"] = [kind, round(dt, 2)]
                    if vids:
                        best = min(vids, key=lambda d: abs((getattr(_vattr(d), 'h', 0) or 0) - 720))
                        kind, dt, nb = await _timed_get(app, best, (best.size // 2) // MB * MB, True)
                        print(f"   GetFile חלופה {getattr(_vattr(best), 'h', '?')}p: {kind}  {dt:.2f}s")
                        if kind.startswith("CDN"):
                            report["cdn"] += 1
                    if hls and not shown_playlist:
                        try:
                            data = await _download_small(app, hls[0])
                            print("   ── פלייליסט לדוגמה (" + _fname(hls[0]) + "):")
                            for line in data.decode("utf-8", "replace").splitlines()[:14]:
                                print("     ", line)
                            shown_playlist = True
                        except Exception as e:
                            print("   ⚠ הורדת פלייליסט נכשלה:", e)
                    report["items"].append(item)
    finally:
        await app.stop()
    out = DATA / "tgq_probe.json"
    try:
        out.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    except Exception:
        out = None
    c = report["checked"]
    print("\n══════════ סיכום ══════════")
    print(f"נבדקו {c} סרטים")
    print(f"עם איכויות של טלגרם (alt video): {report['with_alt']}/{c}")
    print(f"עם פלייליסט HLS של טלגרם:       {report['with_hls']}/{c}")
    print(f"תשובות CDN redirect:             {report['cdn']}")
    if out:
        print("פירוט מלא:", out)


if __name__ == "__main__":
    asyncio.run(main())
