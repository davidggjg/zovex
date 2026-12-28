#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: הקישור שמוצג להעתקה ב-APK הוא הקבוע (/zovex.apk) ולא זה עם מספר הגרסה.
#   python3 fix_panel_apk_fixed.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
OLD = 'value="${E(s.public_url)}" id="zvaUrl"'
NEW = 'value="${E(s.public_url ? location.origin + "/zovex.apk" : "")}" id="zvaUrl"'
s = open(P, encoding="utf-8").read()
if mode == "--revert":
    if NEW in s:
        open(P, "w", encoding="utf-8").write(s.replace(NEW, OLD)); print("✓ הפאנל שוחזר")
    else:
        print("אין מה לשחזר")
    sys.exit(0)
if NEW in s:
    print("✓ הפאנל כבר מציג את הקישור הקבוע"); sys.exit(0)
if OLD not in s:
    print("ℹ️ לא מצאתי את שורת הקישור בפאנל — הקישור הקבוע עובד בכל מקרה"); sys.exit(0)
if mode == "--check":
    print("✓ בדיקת פאנל עברה"); sys.exit(0)
shutil.copy2(P, P + ".bak_apkfixed")
open(P, "w", encoding="utf-8").write(s.replace(OLD, NEW))
print("✓ הפאנל מציג עכשיו את הקישור הקבוע")
