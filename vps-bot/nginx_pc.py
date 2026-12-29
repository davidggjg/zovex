#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nginx_pc — /ZOVEX-Setup.exe ו-/pc.json מוגשים ישר מהדיסק (כולל המשך הורדה שנקטעה), בלי לעבור דרך השרת של הצפייה.
    python3 nginx_pc.py <site.conf> <תיקייה> [--revert]"""
import re, sys
A, Z = "# zovex-pc begin", "# zovex-pc end"


def main():
    path, d = sys.argv[1], sys.argv[2].rstrip("/")
    s = open(path, encoding="utf-8").read()
    out = re.sub(r"\n[ \t]*" + A + r".*?" + Z + r"[^\n]*", "", s, flags=re.S)
    if "--revert" not in sys.argv:
        block = """
    %s
    location = /ZOVEX-Setup.exe {
        alias %s/ZOVEX-Setup.exe;
        types { }
        default_type application/octet-stream;
        add_header Content-Disposition 'attachment; filename="ZOVEX-Setup.exe"' always;
        add_header X-Content-Type-Options nosniff always;
        add_header Cache-Control "no-cache" always;
    }
    location = /pc.json {
        alias %s/pc.json;
        default_type application/json;
        add_header Cache-Control "no-cache" always;
    }
    %s""" % (A, d, d, Z)
        # בכל server שמגיש את האתר, ישר אחרי שורת ה-root שלו (לא root שבתוך location)
        flat = re.sub(r"#[^\n]*", lambda m: " " * len(m.group(0)), out)
        ends = [m.end() for m in re.finditer(r"^[ \t]*root[ \t]+/opt/zovex-site/?[ \t]*;[^\n]*", out, re.M)
                if flat.count("{", 0, m.start()) - flat.count("}", 0, m.start()) == 1]
        if not ends:
            sys.exit("❌ לא מצאתי את שורת ה-root של האתר, לא נוגעים בקובץ")
        for e in reversed(ends):
            out = out[:e] + block + out[e:]
    if out != s:
        open(path, "w", encoding="utf-8").write(out)
    print("✓ nginx עודכן" if out != s else "✓ nginx כבר מוכן")


if __name__ == "__main__":
    main()
