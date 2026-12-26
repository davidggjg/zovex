"""כל המגע עם טלגרם (Telethon) נמצא כאן בלבד."""
import asyncio
import copy
import hashlib
import logging
import os
import secrets
from contextlib import contextmanager

from telethon import TelegramClient, errors, functions, types

from . import config as C
from .errors import Flood, LoggedOut, Net, NoAccess, NoSpace, Rejected

log = logging.getLogger("tg")


def new_client(session, **kw):
    return TelegramClient(str(session), C.API_ID, C.API_HASH, device_model="Channel Backup",
                          system_version="Linux", app_version="1.0", connection_retries=5,
                          retry_delay=2, flood_sleep_threshold=30, **kw)


@contextmanager
def translate():
    try:
        yield
    except (Flood, LoggedOut, Net, NoAccess, NoSpace, Rejected):
        raise
    except errors.RPCError as e:
        code = getattr(e, "code", None)
        if isinstance(e, errors.FloodWaitError) or code == 420:
            raise Flood(int(getattr(e, "seconds", 60) or 60)) from e
        if isinstance(e, errors.PeerFloodError):     # טלגרם סימנה את החשבון: מנוחה של יממה, בלי ניסיונות חוזרים
            raise Flood(86400) from e
        if isinstance(e, (errors.UnauthorizedError, errors.AuthKeyError)):
            raise LoggedOut(type(e).__name__) from e
        if isinstance(e, (errors.ForbiddenError, errors.ChannelPrivateError, errors.ChatAdminRequiredError,
                          errors.UserBannedInChannelError, errors.ChannelInvalidError)):
            raise NoAccess("אין הרשאה בערוץ (%s)" % type(e).__name__) from e
        if isinstance(e, (errors.ServerError, errors.TimedOutError)) or (code or 0) >= 500 or (code or 0) < 0:
            raise Net(type(e).__name__) from e
        raise Rejected(type(e).__name__) from e
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError) as e:
        raise Net(type(e).__name__) from e
    except ValueError as e:
        if "unsuccessful" in str(e):
            raise Net("RequestFailed") from e
        raise


def is_file(m):
    """קובץ או תמונה אמיתיים, לא תצוגה מקדימה של קישור."""
    md = getattr(m, "media", None)
    if isinstance(md, types.MessageMediaDocument):
        return isinstance(md.document, types.Document)
    return isinstance(md, types.MessageMediaPhoto) and isinstance(md.photo, types.Photo)


def file_name(m):
    if isinstance(m.media, types.MessageMediaPhoto):
        return "תמונה %d" % m.id
    for a in m.media.document.attributes:
        if isinstance(a, types.DocumentAttributeFilename) and a.file_name:
            return a.file_name
    return "קובץ %d" % m.id


def file_size(m):
    return int((m.file.size if m.file else 0) or 0)


def fingerprint(m):
    """זיהוי עותק: מסמך לפי שם וגודל מדויק, תמונה לפי מידות. ובשניהם הכיתוב."""
    text = (m.message or "")[:200]
    if isinstance(m.media, types.MessageMediaPhoto):
        dims = [(s.w, s.h) for s in m.media.photo.sizes if hasattr(s, "w")]
        return ("photo", max(dims) if dims else None, text)
    return ("doc", m.media.document.size, file_name(m) if "קובץ " not in file_name(m) else None, text)


def cut16(s, n):
    """חיתוך לפי יחידות UTF-16, כמו שטלגרם סופרת."""
    b = s.encode("utf-16-le")
    head = b[:n * 2].decode("utf-16-le", "ignore")
    return head, s[len(head):]


class Account:
    def __init__(self, id):
        self.id = id
        self.client = new_client(C.SESSIONS / str(id), receive_updates=False)
        self.src = self.dst = None

    async def connect(self):
        with translate():
            if not self.client.is_connected():
                await self.client.connect()
            me = await self.client.get_me()
            if me is None:
                raise LoggedOut("לא מחובר")
            return " ".join(filter(None, [me.first_name, me.last_name])) or str(me.id), bool(me.premium)

    async def check_access(self):
        with translate():
            found = {}
            async for d in self.client.iter_dialogs():
                if d.id in (C.SOURCE_ID, C.BACKUP_ID):
                    found[d.id] = d.entity
                    if len(found) == 2:
                        break
            src, dst = found.get(C.SOURCE_ID), found.get(C.BACKUP_ID)
            if src is None or isinstance(src, types.ChannelForbidden):
                raise NoAccess("לא חבר בערוץ המקור")
            if dst is None or isinstance(dst, types.ChannelForbidden):
                raise NoAccess("לא חבר בערוץ הגיבוי")
            if getattr(src, "noforwards", False) and not (src.creator or src.admin_rights):
                raise NoAccess("ערוץ המקור חוסם שמירת תוכן. צריך לכבות את זה בערוץ, או להפוך את החשבון למנהל בו")
            if getattr(dst, "broadcast", False) and not (
                    dst.creator or (dst.admin_rights and dst.admin_rights.post_messages)):
                raise NoAccess("אין הרשאת פרסום בערוץ הגיבוי")
            self.src = await self.client.get_input_entity(src)
            self.dst = await self.client.get_input_entity(dst)

    async def scan(self, cursor):
        """מחזיר מנות של (קבצים, מיקום אחרון)."""
        with translate():
            rows, last, n = [], cursor, 0
            async for m in self.client.iter_messages(self.src, reverse=True, min_id=cursor):
                last, n = m.id, n + 1
                if is_file(m):
                    rows.append((m.id, file_name(m), file_size(m)))
                if n % 100 == 0:
                    yield rows, last
                    rows = []
            if last != cursor:
                yield rows, last

    async def fetch(self, msg_id):
        with translate():
            m = await self.client.get_messages(self.src, ids=msg_id)
            return m if m is not None and is_file(m) else None

    async def last_backup_id(self):
        with translate():
            r = await self.client.get_messages(self.dst, limit=1)
            return r[0].id if r else 0

    async def find_copy(self, m, after, taken):
        want = fingerprint(m)
        with translate():
            async for d in self.client.iter_messages(self.dst, reverse=True, min_id=after):
                if is_file(d) and not taken(d.id) and fingerprint(d) == want:
                    return d.id
        return None

    async def download(self, m, path, progress):
        with translate():
            if isinstance(m.media, types.MessageMediaPhoto):
                data = await self.client.download_media(m, file=bytes)
                if not data:
                    raise Net("הורדת התמונה נכשלה")
                with open(path, "wb") as f:
                    f.write(data)
                progress(len(data))
                return
            size = m.media.document.size
            box = {"doc": m.media.document}
            todo = iter(range((size + C.PART - 1) // C.PART))
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                if size:
                    try:
                        os.posix_fallocate(fd, 0, size)
                    except OSError as e:
                        raise NoSpace() from e

                async def chunk(i):
                    await progress.gate()
                    want = min(C.PART, size - i * C.PART)
                    err = None
                    for attempt in range(5):
                        doc = box["doc"]
                        it = self.client.iter_download(doc, offset=i * C.PART, limit=1, chunk_size=C.PART,
                                                       request_size=C.PART, file_size=size)
                        try:
                            async for b in it:
                                if len(b) != want:
                                    raise Net("חלק חסר בהורדה")
                                os.pwrite(fd, b, i * C.PART)
                                progress(len(b))
                                return
                            raise Net("חלק ריק בהורדה")
                        except (errors.FileReferenceExpiredError, errors.FileReferenceInvalidError) as e:
                            err = e
                            if box["doc"] is doc:     # הקישור לקובץ פג, מבקשים אותו מחדש
                                fresh = await self.fetch(m.id)
                                if fresh is None:
                                    raise Rejected("הקובץ נמחק מהמקור")
                                box["doc"] = fresh.media.document
                        except (Net, OSError, asyncio.TimeoutError) as e:
                            err = e
                            await asyncio.sleep(1 + attempt)
                        finally:
                            close = getattr(it, "close", None)
                            if close:
                                await close()
                    raise err

                await lanes(todo, chunk)
            finally:
                os.close(fd)

    async def upload(self, path, name, progress):
        size = os.path.getsize(path)
        if not size:
            raise Rejected("קובץ ריק")
        parts = (size + C.PART - 1) // C.PART
        fid = secrets.randbits(63)
        big = size > 10 * 1024 * 1024
        with translate(), open(path, "rb") as f:
            async def part(i):
                await progress.gate()
                f.seek(i * C.PART)
                data = f.read(C.PART)
                req = (functions.upload.SaveBigFilePartRequest(fid, i, parts, data) if big
                       else functions.upload.SaveFilePartRequest(fid, i, data))
                for attempt in range(5):
                    try:
                        if await self.client(req):
                            progress(len(data))
                            return
                    except (OSError, asyncio.TimeoutError, errors.ServerError):
                        if attempt == 4:
                            raise
                    await asyncio.sleep(1 + attempt)
                raise Net("חלק לא נקלט בהעלאה")

            await lanes(iter(range(parts)), part)
            if big:
                return types.InputFileBig(fid, parts, name)
            f.seek(0)
            return types.InputFile(fid, parts, name, hashlib.md5(f.read()).hexdigest())

    async def build_media(self, m, handle):
        if isinstance(m.media, types.MessageMediaPhoto):
            return types.InputMediaUploadedPhoto(file=handle, spoiler=m.media.spoiler)
        doc = m.media.document
        keep = (types.DocumentAttributeFilename, types.DocumentAttributeVideo, types.DocumentAttributeAudio,
                types.DocumentAttributeImageSize, types.DocumentAttributeAnimated)
        attrs = [a for a in doc.attributes if isinstance(a, keep)]
        playable = any(isinstance(a, keep[1:3] + keep[4:]) for a in attrs)
        animated = any(isinstance(a, types.DocumentAttributeAnimated) for a in attrs)
        thumb = None
        if doc.thumbs:
            try:       # תמונה ממוזערת היא תוספת, בלעדיה הקובץ עדיין עולה
                t = await self.client.download_media(m, file=bytes, thumb=-1)
                if t and len(t) <= 200 * 1024:
                    thumb = await self.client.upload_file(t, file_name="thumb.jpg")
            except (errors.RPCError, OSError, ValueError, TypeError, asyncio.TimeoutError):
                thumb = None
        return types.InputMediaUploadedDocument(
            file=handle, mime_type=doc.mime_type or "application/octet-stream", attributes=attrs, thumb=thumb,
            force_file=not playable, nosound_video=(playable and not animated) or None,
            spoiler=m.media.spoiler, video_cover=await self.cover(m), video_timestamp=m.media.video_timestamp)

    async def cover(self, m):
        """תמונת השער שהוגדרה לסרטון. נפרדת מהתמונה הממוזערת, ולכן מועלית לבד."""
        photo = getattr(m.media, "video_cover", None)
        if not isinstance(photo, types.Photo):
            return None
        for attempt in range(3):
            try:
                data = await self.client.download_media(photo, file=bytes)
                up = await self.client.upload_file(data, file_name="cover.jpg")
                r = await self.client(functions.messages.UploadMediaRequest(
                    peer=self.dst, media=types.InputMediaUploadedPhoto(file=up)))
                return types.InputPhoto(r.photo.id, r.photo.access_hash, r.photo.file_reference)
            except (errors.RPCError, OSError, ValueError, TypeError, AttributeError, asyncio.TimeoutError) as e:
                log.warning("cover %s: %s", m.id, type(e).__name__)      # בלי שער הקובץ עדיין עולה
                await asyncio.sleep(1 + attempt)
        return None

    async def send(self, m, media, random_id):
        text = m.message or ""
        ents = [e for e in (m.entities or []) if not isinstance(e, types.MessageEntityMentionName)]

        async def go(text, ents):
            return await self.client(functions.messages.SendMediaRequest(
                peer=self.dst, media=media, message=text, random_id=random_id, entities=ents or None,
                invert_media=m.invert_media or None))
        with translate():
            rest = ""
            try:
                try:
                    res = await go(text, ents)
                except errors.MediaCaptionTooLongError:
                    head, rest = cut16(text, 1024)
                    at = len16(head)
                    res = await go(head, part_ents(ents, 0, at))
            except errors.RandomIdDuplicateError:
                return None           # כבר נשלח קודם באותו מזהה
            new_id = next((u.id for u in getattr(res, "updates", [])
                           if isinstance(u, types.UpdateMessageID) and u.random_id == random_id), None)
            if rest:
                try:
                    while rest:
                        head, rest = cut16(rest, 4096)
                        await self.client.send_message(self.dst, head, formatting_entities=part_ents(
                            ents, at, at + len16(head)), reply_to=new_id, link_preview=False)
                        at += len16(head)
                except (errors.RPCError, OSError, ValueError, asyncio.TimeoutError):
                    pass              # הקובץ כבר עלה, אסור להעלות אותו שוב בגלל המשך הכיתוב
            return new_id

    async def close(self, logout=False):
        try:
            if logout and self.client.is_connected():
                await self.client.log_out()
            else:
                await self.client.disconnect()
        except (errors.RPCError, OSError, asyncio.TimeoutError):
            pass


def len16(text):
    return len(text.encode("utf-16-le")) // 2


def part_ents(ents, a, b):
    """העיצוב (מודגש, קישורים וכו') ששייך לקטע a..b של התיאור."""
    out = []
    for e in ents:
        s, t = max(e.offset, a), min(e.offset + e.length, b)
        if s < t:
            e = copy.copy(e)
            e.offset, e.length = s - a, t - s
            out.append(e)
    return out


async def lanes(items, fn):
    """מריץ fn על כל הפריטים, C.LANES במקביל. כשל אחד מבטל את השאר."""
    async def lane():
        for i in items:
            await fn(i)
    tasks = [asyncio.ensure_future(lane()) for _ in range(C.LANES)]
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
