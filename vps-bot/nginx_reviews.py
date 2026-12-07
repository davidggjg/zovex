#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nginx_reviews — מעביר /reviews/ ל-FastAPI. בלי זה nginx מגיש את דף האתר (200 text/html).
  משכפל את בלוק ה-location של /feedback/ (אותן הגדרות פרוקסי) עם הנתיב /reviews/.
    python3 nginx_reviews.py <site.conf> [--check|--revert]   ·   אחרי: nginx -t && systemctl reload nginx"""
import re, shutil, sys
MARK = "# [zv-reviews]"

def _block(src, start):
    i = src.index("{", start); depth = 0
    for j in range(i, len(src)):
        if src[j] == "{": depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0: return src[start:j + 1]
    raise ValueError("סוגריים לא מאוזנים")

def main():
    if len(sys.argv) < 2: print(__doc__); return 2
    path, arg = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    src = open(path, encoding="utf-8").read()
    if arg == "--revert":
        out = re.sub(r"\n[ \t]*" + re.escape(MARK) + r"\n[ \t]*location /reviews/[^\n]*(?:\n(?![ \t]*location )[^\n]*)*?\}[^\n]*", "", src)
        if out == src: print("אין מה לשחזר"); return 0
        shutil.copy2(path, path + ".bak_reviews"); open(path, "w", encoding="utf-8").write(out); print("✓ שוחזר"); return 0
    if re.search(r"location\s+(=\s*|\^~\s*)?/reviews", src): print("✓ /reviews כבר מנותב"); return 0
    ms = list(re.finditer(r"^([ \t]*)location\s+/feedback/?\s*\{", src, re.M))
    if not ms: print("❌ לא נמצא location /feedback/ בקובץ"); return 1
    out = src; shown = ""
    for m in reversed(ms):
        blk = _block(out, m.start())
        new = blk.replace("/feedback/", "/reviews/", 1).replace("/feedback ", "/reviews/ ", 1)
        end = m.start() + len(blk)
        out = out[:end] + "\n" + m.group(1) + MARK + "\n" + new + out[end:]
        shown = new
    if arg == "--check": print("✓ בדיקה עברה:\n" + shown); return 0
    shutil.copy2(path, path + ".bak_reviews"); open(path, "w", encoding="utf-8").write(out)
    print(f"✓ נוסף ב-{len(ms)} בלוקים:", shown.strip().splitlines()[0]); return 0
if __name__ == "__main__": sys.exit(main())
