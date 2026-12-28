#!/usr/bin/env python3
# ZOVEX · [movie_cache] מחבר את zv_movie_cache.py ל-main.py. נקודת חיבור אחת, בתחילת stream_from_channel.
#   python3 fix_movie_cache.py [main.py] [--check|--revert]
import os, py_compile, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/main.py"
TAG, BAK = "[movie_cache]", P + ".bak_movie_cache"
ANCHOR = "async def stream_from_channel(chat_id: int, message_id: int, request: Request):\n"
LOAD = '''# [movie_cache] סרט שצופים בו יורד לדיסק ומוגש משם. הכול ב-zv_movie_cache.py; תקלה שם = המסלול הרגיל.
try:
    import zv_movie_cache as _mcache
    _mcache.setup(globals())
except Exception as _mce:
    _mcache = None
    log.warning("mcache: לא נטען: %s", _mce)

'''
HOOK = '''    if _mcache is not None:                      # [movie_cache]
        _mcr = await _mcache.serve(chat_id, message_id, request)
        if _mcr is not None:
            return _mcr
'''
NEED = ["def _channel_range_gen(", "async def stream_meta(", "def parse_range(", "def _edge_region(", "def _edge_read(",
        "EDGE_HEAD =", "async def _stagger_new_stream(", "def _prewarm_dc(", "class StreamGap", "def check_panel_password(",
        "_bot_streams", "_stream_bots", "CORS_MEDIA =", "StreamingResponse", "HTTPException", "\nlog = "]
s = open(P, encoding="utf-8").read()
if "--check" in sys.argv:
    print("מוחל" if TAG in s else "לא מוחל"); sys.exit(0 if TAG in s else 1)
if "--revert" in sys.argv:          # מסירים רק את מה שהוספנו, כדי לא למחוק תיקונים שהותקנו אחר כך
    if TAG not in s: print("לא מוחל"); sys.exit(0)
    if s.count(LOAD) != 1 or s.count(HOOK) != 1: sys.exit("❌ הקוד שונה מהצפוי — לא נגעתי. גיבוי: " + BAK)
    new = s.replace(LOAD, "").replace(HOOK, "")
else:
    if TAG in s: print("✅ כבר מוחל"); sys.exit(0)
    miss = [n.strip() for n in NEED if n not in s]
    if miss: sys.exit("❌ חסר ב-main.py: %s — לא נגעתי בכלום" % ", ".join(miss))
    if s.count(ANCHOR) != 1: sys.exit("❌ stream_from_channel לא נמצא בגרסה הצפויה — לא נגעתי בכלום")
    new = s.replace(ANCHOR, LOAD + ANCHOR + HOOK)
tmp = P + ".tmp_mc.py"
open(tmp, "w", encoding="utf-8").write(new)
try: py_compile.compile(tmp, cfile=tmp + "c", doraise=True)
except py_compile.PyCompileError as e: os.remove(tmp); sys.exit(f"❌ לא מתקמפל — לא נגעתי בכלום\n{e}")
os.remove(tmp + "c")
if "--revert" not in sys.argv: shutil.copy2(P, BAK)
shutil.copymode(P, tmp); os.replace(tmp, P)
print("↩️ הוסר" if "--revert" in sys.argv else "✅ חובר (גיבוי: %s)" % BAK)
