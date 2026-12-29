#!/usr/bin/env python3
"""תמונות לעיצוב החדש של אתר הדרמות: מנקה מסגרות עיגול ושוליים, ומרכיב כל לוגו לפוסטר 4:5 בלי לחתוך כיתוב."""
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageStat

W, H = 560, 700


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


def _round(im):
    """עיגול על רקע בהיר: ארבע הפינות חלקות ובאותו צבע בהיר."""
    n = max(6, im.width // 28)
    w, h = im.size
    cs = [im.crop(c) for c in ((0, 0, n, n), (w - n, 0, w, n), (0, h - n, n, h), (w - n, h - n, w, h))]
    return abs(w - h) < 6 and all(_flat(c, 14) for c in cs) and min(min(ImageStat.Stat(c).mean) for c in cs) > 170


def _inner(im):
    """מתוך העיגול: רצועת התמונה עצמה, בלי הטבעת ובלי המילוי האפור שמעל ומתחת."""
    w, h = im.size
    grey = lambda y: _greyrow(im, y)
    mid = h // 2
    t, b = mid, mid
    while t > h * .09 and not grey(t - 3): t -= 2
    while b < h * .91 and not grey(b + 3): b += 2
    half = max(abs(mid - t), abs(b - mid)) / (h / 2)
    x = (1 - (max(0, .95 ** 2 - min(half, .72) ** 2)) ** .5) / 2 * w
    if half > .72: t, b = int(h * .14), int(h * .86)
    return im.crop((int(x), t + 3, int(w - x), b - 3))


def _greyrow(im, y):
    w = im.width
    s = im.crop((int(w * .36), y, int(w * .64), y + 2))
    m = ImageStat.Stat(s)
    return max(m.stddev) < 12 and min(m.mean) > 185 and max(m.mean) - min(m.mean) < 16


def poster(src, dst):
    im = Image.open(src).convert("RGB")
    if _round(im): im = _inner(im)
    im = _trim(im)
    k = max(W / im.width, H / im.height)
    bg = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    r = im.width / im.height
    if r < .83:                       # כבר פוסטר עומד
        out = bg
    else:
        bg = ImageEnhance.Brightness(ImageEnhance.Color(bg.filter(ImageFilter.GaussianBlur(38))).enhance(1.25)).enhance(.62)
        ah = round(W / r)
        art = im.resize((W, ah), Image.LANCZOS)
        y = H - ah if r < 1.12 else round((H - ah) * .56)
        m = Image.new("L", (W, ah), 255)
        d, f = ImageDraw.Draw(m), min(90, ah // 4)
        for i in range(f):
            v = round(255 * (i / f) ** 1.3)
            d.line((0, i, W, i), fill=v)
            if y + ah < H: d.line((0, ah - 1 - i, W, ah - 1 - i), fill=v)
        bg.paste(art, (0, y), m)
        out = bg
    out.save(dst, "WEBP", quality=80, method=4)
    return out.resize((1, 1), Image.BOX).getpixel((0, 0))
