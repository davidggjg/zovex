#!/usr/bin/env python3
# ZOVEX · [vh_mkv_cut] MKV בלי קול בדפדפן: ההמרה דילגה על תחילת כל מקטע.
#   python3 fix_vh_mkv_cut.py [main.py] [--check|--revert]
# זמן הקפיצה "המפוצה" (הנקודה הבאה + 0.1) התאים רק לווידאו מועתק. כל מה שמקודד — הקול תמיד,
# והווידאו ב-HEVC — מתחיל בדיוק בזמן שביקשו, ולכן חסר בו מרווח שלם. נמדד על טינטין: 10.5 מתוך 20.8 שניות.
import os, py_compile, shutil, sys, warnings
warnings.filterwarnings("ignore")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
TAG, BAK = "[vh_mkv_cut]", P + ".bak_vh_mkv_cut"
PAIRS = [
('''    seek_at = ent[2] if len(ent) > 2 and ent[2] is not None else start
''',
'''    # [vh_mkv_cut] קופצים בדיוק להתחלה: מה שמקודד נחתך שם, ובווידאו מועתק
    # ‎-copypriorss 0‎ זורק את מה שלפניה. קודם חסרה תחילת כל מקטע.
    _mkv = len(ent) > 2
    _copy = info.get("video_ok", True)
    seek_at = max(0.0, start - 0.002) if _mkv and _copy else start
'''),
('''        *_vf_vcodec_args(info),
        "-c:a", "aac", "-ac", "2", "-b:a", _VF_ABR, "-ar", "48000",
''',
'''        *_vf_vcodec_args(info),
        *(["-copypriorss", "0"] if _mkv and _copy else []),   # [vh_mkv_cut]
        "-c:a", "aac", "-ac", "2", "-b:a", _VF_ABR, "-ar", "48000",
'''),
('''        while j < len(cues) - 1 and (j - i < 2 or cues[j] - start
                                     < _MKV_SEG_TARGET):
''',
'''        # [vh_mkv_cut] אין יותר פיצוי, ולכן מספיק מרווח אחד: מקטעים קצרים, התחלה מהירה
        while j < len(cues) - 1 and cues[j] - start < _MKV_SEG_TARGET:
'''),
('''    return _VF_CACHE_DIR / f"{chat}_{msg}" / f"s{seg}.ts"
''',
'''    # [vh_mkv_cut] תיקייה חדשה ל-MKV: המקטעים שכבר שמורים חתוכים. הם יתפנו לבד
    _k = "_k2" if (int(chat), int(msg)) in _mkv_plan_cache else ""
    return _VF_CACHE_DIR / f"{chat}_{msg}{_k}" / f"s{seg}.ts"
'''),
]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
rev = "--revert" in sys.argv
if rev and TAG not in s: print("לא מוחל"); sys.exit(0)
if not rev and TAG in s: print("✅ כבר מוחל"); sys.exit(0)
new = s
for a, b in PAIRS:
    if rev: a, b = b, a
    if new.count(a) != 1: sys.exit("❌ הקוד שונה מהצפוי — לא נגעתי בכלום:\n" + a.strip().splitlines()[0])
    new = new.replace(a, b)
tmp = P + ".tmp_cut.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, cfile=tmp + "c", doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
os.remove(tmp + "c")
if not rev: shutil.copy2(P, BAK)
shutil.copymode(P, tmp); os.replace(tmp, P)
print("↩️ הוסר" if rev else "✅ תוקן (גיבוי: %s)" % BAK)
