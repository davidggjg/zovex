#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: חיפוש TMDB גם לפי מזהה/קישור (דורש fix_tmdb_id בשרת), והמזהה שנבחר נשמר בפריט (tmdb_id).
#   python3 fix_panel_tmdb_id.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
TAG = "<!-- [tmdb_id] -->"
END = "<!-- [/tmdb_id] -->"
PH_OLD = '<input id="tmdbq" placeholder="שם סרט/סדרה…"'
PH_NEW = '<input id="tmdbq" placeholder="שם, או מזהה/קישור TMDB (למשל 2661)"'
A = '<div id="tmdbRes"></div>'
ADD = A + TAG + r'''<script>
/* [tmdb_id] המזהה של מה שנבחר ב-TMDB נשמר בפריט; בעריכה נשמר המזהה הקיים */
let _zvTmdb=null;
window.addEventListener("load",()=>{
  const wrap=(fn,after)=>{ const o=window[fn]; if(typeof o!=="function") return;
    window[fn]=function(...a){ const r=o.apply(this,a); after(a,r); return r; }; };
  wrap("pickTmdb",a=>{ const x=window["_t"+a[0]]; if(!x||!x.tmdb_id) return;
    _zvTmdb={id:x.tmdb_id,type:x.type};
    const el=document.getElementById("tmdbRes"); if(el) el.innerHTML='<span class="ok">מולא ✓ · TMDB '+x.tmdb_id+'</span>'; });
  wrap("startEdit",a=>{ const m=(movies||[]).find(x=>String(x.id)===String(a[0]));
    _zvTmdb=m&&m.tmdb_id?{id:m.tmdb_id,type:m.tmdb_type||null}:null; });
  wrap("openAdd",()=>{ _zvTmdb=null; });
  wrap("clearForm",()=>{ _zvTmdb=null; });
  wrap("buildEntry",(a,e)=>{ if(e&&_zvTmdb){ e.tmdb_id=_zvTmdb.id; if(_zvTmdb.type) e.tmdb_type=_zvTmdb.type; } });
});
</script>''' + END


def main():
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        i = s.index(TAG); j = s.index(END, i) + len(END)
        s = (s[:i] + s[j:]).replace(PH_NEW, PH_OLD)
        open(P, "w", encoding="utf-8").write(s); print("✓ הפאנל שוחזר"); return 0
    if TAG in s:
        print("✓ הפאנל כבר מעודכן"); return 0
    assert s.count(A) == 1, "לא נמצא חיפוש TMDB בפאנל"
    out = s.replace(A, ADD, 1).replace(PH_OLD, PH_NEW, 1)
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, P + ".bak_tmdbid")
    open(P, "w", encoding="utf-8").write(out); print("✓ הפאנל עודכן"); return 0


if __name__ == "__main__":
    sys.exit(main())
