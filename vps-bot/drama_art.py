#!/usr/bin/env python3
"""תמונות לאתר הדרמות, רק מהלוגואים הקיימים: בלי עיגולים, בלי שוליים ובלי טשטוש. כולן באותה מידה,
התמונה צמודה למעלה ונמסה למטה לצבע שלה, ושם יושב שם הסדרה."""
import colorsys
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageStat

W, H = 560, 660
# לוגואים שהחיתוך האוטומטי לא מספיק להם: (שמאל, למעלה, ימין, למטה) כחלק מהתמונה
BOX = {
    "קיץ צמא": (.17, .09, .83, .73), "איפה אתה אחי": (.2, .15, .8, .74), "אהובתי זאת את 2": (.235, .21, .75, .85),
    "קו האהבה": (.215, .2, .77, .86), "אשרף טק": (.15, .12, .85, .82), "באר שחורה": (.15, .11, .85, .81),
    "היורש 2": (.33, .31, .94, .75), "העיר הרחוקה עונה 3": (.05, .3, .68, .76),
    "עומק — Deep": (.095, .02, .87, .94), "לילה של קליעים": (.165, .06, .845, .88),
}


def _flat(strip, tol=9):
    return max(ImageStat.Stat(strip).stddev) < tol


def _trim(im):
    """מוריד פסים חלקים (לבן, אפור, שחור) מהצדדים."""
    w, h = im.size
    l, t, r, b = 0, 0, w, h
    while l < w * .3 and _flat(im.crop((l, int(h * .1), l + 2, int(h * .9)))): l += 2
    while w - r < w * .3 and _flat(im.crop((r - 2, int(h * .1), r, int(h * .9)))): r -= 2
    while t < h * .36 and _flat(im.crop((l, t, r, t + 2))): t += 2
    while h - b < h * .36 and _flat(im.crop((l, b - 2, r, b))): b -= 2
    return im.crop((l, t, r, b)) if r - l > w * .35 and b - t > h * .25 else im


def _corners(im):
    n = max(6, im.width // 28)
    w, h = im.size
    return [im.crop(c) for c in ((0, 0, n, n), (w - n, 0, w, n), (0, h - n, n, h), (w - n, h - n, w, h))]


def _kind(im):
    """light = עיגול על רקע בהיר, dark = עיגול על רקע שחור, '' = תמונה רגילה."""
    cs = _corners(im)
    if abs(im.width - im.height) > 6 or not all(_flat(c, 14) for c in cs): return ""
    m = [ImageStat.Stat(c).mean for c in cs]
    if min(map(min, m)) > 170: return "light"
    e = im.resize((64, 64)).convert("L").load()      # שחור רק בפינות, לא לאורך הצדדים
    side = [max(e[i, 32] for i in range(4)), max(e[63 - i, 32] for i in range(4)), max(e[32, i] for i in range(4))]
    return "dark" if max(map(max, m)) < 14 and min(side) > 40 else ""


def _greyrow(im, y):
    w = im.width
    m = ImageStat.Stat(im.crop((int(w * .36), y, int(w * .64), y + 2)))
    return max(m.stddev) < 12 and min(m.mean) > 185 and max(m.mean) - min(m.mean) < 16


def _inner(im):
    """מתוך העיגול: התמונה עצמה, בלי הטבעת ובלי המילוי האפור."""
    w, h = im.size
    t = b = h // 2
    while t > h * .09 and not _greyrow(im, t - 3): t -= 2
    while b < h * .91 and not _greyrow(im, b + 3): b += 2
    half = max(h // 2 - t, b - h // 2) / (h / 2)
    if half > .72: t, b, half = int(h * .13), int(h * .87), .60
    x = (1 - (.92 ** 2 - half ** 2) ** .5) / 2 * w
    return im.crop((int(x), t + 3, int(w - x), b - 3))


def _tone(im):
    """צבע הבסיס של הכרטיס: הגוון הבולט בתמונה חוץ מגוני עור, כהה מספיק לכיתוב לבן."""
    bins = [0.0] * 24
    for p in im.resize((40, 40), Image.BOX).getdata():
        h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in p))
        bins[int(h * 24) % 24] += s * (1 - abs(2 * l - 1)) * (.22 if .02 < h < .15 else 1)
    k = max(range(24), key=lambda i: bins[i] + .5 * (bins[i - 1] + bins[(i + 1) % 24]))
    h = (k + .5) / 24
    if .06 < h < .3: h = .985                       # חום וזית נראים מלוכלך ככרטיס: עוברים לבורדו
    s = min(.7, .34 + bins[k] / 420)
    return tuple(round(v * 255) for v in colorsys.hls_to_rgb(h, .125, s))


def compose(src):
    im = Image.open(src).convert("RGB")
    name = re.sub(r"^\d+_|__[0-9a-f]{12}$", "", Path(src).stem)
    k = "box" if name in BOX else _kind(im)
    if k == "box": im = im.crop([round(v * im.width) for v in BOX[name]])
    if k == "light": im = _inner(im)
    if k == "dark": m = .135; im = im.crop((int(im.width * m), int(im.height * m), int(im.width * (1 - m)), int(im.height * (1 - m))))
    if k != "box": im = _trim(im)
    w, h = im.size
    if w / h > 1.38:
        nw = round(h * 1.38); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    elif w / h < .84:
        nh = round(w / .84); y = round((h - nh) * .3); im = im.crop((0, y, w, y + nh))
    ah = round(W * im.height / im.width)
    art, c = im.resize((W, ah), Image.LANCZOS), _tone(im)
    out = Image.new("RGB", (W, H), c)
    mask, f = Image.new("L", (W, ah), 255), 150
    d = ImageDraw.Draw(mask)
    for i in range(f):
        t = max(0, i - 22) / (f - 22)
        d.line((0, ah - 1 - i, W, ah - 1 - i), fill=round(255 * t * t * (3 - 2 * t)))
    out.paste(art, (0, 0), mask)
    return out, c


def poster(src, dst):
    im, c = compose(src)
    im.save(dst, "WEBP", quality=82, method=4)
    return c
