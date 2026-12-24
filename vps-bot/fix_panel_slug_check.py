#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: בדיקה חיה אם "כתובת URL באנגלית" כבר תפוסה (בהוספה/עריכה ובשידורים חיים).
# רק תצוגה בפאנל — לא משנה שמירה, שרת או אתר.
#   python3 fix_panel_slug_check.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
TAG = "<!-- [slug_check] -->"
END = "<!-- [/slug_check] -->"
A = '<input id="f_slug" dir="ltr" placeholder="נוצר אוטומטית">'
A2 = '<input id="l_slug" dir="ltr" placeholder="news12">'
H2 = '<div id="l_slugHint" style="font-size:12px;margin:-4px 0 8px"></div>'
ADD = A + TAG + r'''<div id="slugHint" style="font-size:12px;margin:-4px 0 8px"></div>
<script>
/* [slug_check] אותו ניקוי כמו באתר (scripts/slugify.js → cleanForUrl) */
function _slugClean(s){ return String(s||"").replace(/[:–—"'`?#\[\]@!$&()*+,;=.]/g," ").replace(/[/\\%]/g," ").trim().replace(/\s+/g,"-").toLowerCase(); }
function _slugOf(m){
  if(m.custom_slug) return _slugClean(m.custom_slug);
  if(m.series_name) return _slugClean(m.series_name);
  return "";                                   /* סרט בלי כתובת: האתר מוסיף לה מזהה — לא מתנגש */
}
function _slugShow(inputId, hintId, selfId, selfSeries){
  const inp=document.getElementById(inputId), h=document.getElementById(hintId);
  if(!inp||!h) return;
  const want=_slugClean(inp.value);
  if(!want){ h.textContent=""; return; }
  const list=(typeof movies!=="undefined"&&Array.isArray(movies))?movies:[];
  const ser=String(selfSeries||"").trim();
  const hit=list.find(m=>m && String(m.id)!==String(selfId||"") &&
    !(ser && String(m.series_name||"").trim()===ser) && _slugOf(m)===want);
  if(hit){
    const name=hit.series_name||hit.title||hit.id;
    h.style.color="#ff3b30";
    h.textContent="⚠️ הכתובת תפוסה — כבר בשימוש אצל: "+name+". שנה קצת (למשל הוסף שנה או -2).";
  }else{
    h.style.color="#0a8f5a";
    h.textContent="✅ הכתובת פנויה";
  }
}
function slugCheck(){
  const isSer=(document.getElementById("f_kind")||{}).value==="series";
  _slugShow("f_slug","slugHint",typeof editingId!=="undefined"?editingId:null,
            isSer?(document.getElementById("f_series")||{}).value:"");
  _slugShow("l_slug","l_slugHint",typeof liveEditId!=="undefined"?liveEditId:null,"");
}
window.addEventListener("load",()=>{
  ["f_slug","f_series","f_kind","l_slug"].forEach(id=>{ const e=document.getElementById(id);
    if(e){ e.addEventListener("input",slugCheck); e.addEventListener("change",slugCheck); } });
  ["startEdit","openAdd","editLive","liveReset","pickExisting"].forEach(fn=>{
    const o=window[fn]; if(typeof o!=="function") return;
    window[fn]=function(...a){ const r=o.apply(this,a); setTimeout(slugCheck,0); return r; };
  });
});
</script>''' + END


def main():
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        i = s.index(TAG); j = s.index(END, i) + len(END)
        s = s[:i] + s[j:]
        s = s.replace(A2 + H2, A2)
        open(P, "w", encoding="utf-8").write(s); print("✓ הפאנל שוחזר"); return 0
    if TAG in s:
        print("✓ הפאנל כבר בודק כתובות"); return 0
    assert s.count(A) == 1, "לא נמצא שדה 'כתובת URL באנגלית' בפאנל"
    out = s.replace(A, ADD, 1)
    if out.count(A2) == 1:
        out = out.replace(A2, A2 + H2, 1)
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, P + ".bak_slugcheck")
    open(P, "w", encoding="utf-8").write(out)
    print("✓ הפאנל מראה עכשיו אם הכתובת תפוסה"); return 0


if __name__ == "__main__":
    sys.exit(main())
