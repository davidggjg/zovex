#!/usr/bin/env python3
# [new_design] build_site.py של אתר הדרמות: כותב ל-site/old.html, ואז בונה ממנו את העיצוב החדש ב-site/index.html
#   patch_drama_build.py <build_site.py> [--py=/path/python] [--revert]
import os, re, shutil, sys
P = sys.argv[1]
s = open(P, encoding="utf-8").read()
OUT = 'OUTPUT = BASE / "site" / "index.html"\n'
NEW = 'OUTPUT = BASE / "site" / "old.html"      # [new_design] מקור הנתונים. האתר עצמו נבנה בסוף main\n'
END = '    print(f"   פתח בדפדפן: file://{OUTPUT}")\n'
HOOK = '''    import subprocess      # [new_design] העיצוב החדש
    if subprocess.run([%r, str(BASE / "design" / "build_drama_new.py"), str(BASE), "--live"]).returncode:
        print("⚠️ העיצוב החדש לא נבנה, האתר נשאר בגרסה הקודמת")      # [/new_design]
'''
on = "[new_design]" in s
if "--revert" in sys.argv:
    if on:
        s = re.sub(r"    import subprocess      # \[new_design\].*?# \[/new_design\]\n", "", s, flags=re.S)
        if s.count(NEW) != 1: sys.exit("❌ build_site.py השתנה — לא נגעתי")
        s = s.replace(NEW, OUT)
elif not on:
    if s.count(OUT) != 1 or s.count(END) != 1: sys.exit("❌ build_site.py לא כמו שציפיתי — לא נגעתי")
    py = next((a[5:] for a in sys.argv if a.startswith("--py=")), "python3")
    s = s.replace(OUT, NEW).replace(END, END + HOOK % py)
compile(s, P, "exec")
t = P + ".tmp_nd"; open(t, "w", encoding="utf-8").write(s); shutil.copymode(P, t); os.replace(t, P)
