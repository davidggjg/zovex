#!/usr/bin/env python3
# ZOVEX · פאנל [en_slug]: כתובת ריקה מתמלאת לבד מהשם האנגלי של TMDB, ונשמרים גם התמונה הרחבה והשם האנגלי.
#   python3 fix_panel_en_slug.py [admin.html] [--check|--revert]       אין צורך בהפעלה מחדש, רק לרענן את הפאנל
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
TAG, END = "<!-- [en_slug] -->", "<!-- [/en_slug] -->"
A = "</body></html>"
BLOCK = TAG + r'''<script>
(function(){
  let pick=null;                                   /* מה שנבחר ב-TMDB לפריט שבטופס */
  const el=id=>document.getElementById(id);
  const RES=new Set("search live admin panel stream watch api content cast fs vh vt vf assets uploads feedback debug index app legal privacy epg files".split(" "));
  const fold=s=>String(s||"").normalize("NFKD").replace(/[\u0300-\u036f]/g,"");
  const slug=s=>fold(s).replace(/['’`]/g,"").replace(/&/g," and ").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"").slice(0,60).replace(/-+$/,"");
  const latin=s=>!!slug(s) && !/[^\x00-\x7f]/.test((fold(s).match(/\p{L}/gu)||[]).join(""));
  const key=s=>fold(s).toLowerCase().replace(/["'׳״`’]/g,"").replace(/[^\p{L}\p{N}]+/gu," ").trim();
  const isDub=s=>/מדובב|דיבוב/.test(s||"");
  const bare=s=>String(s||"").replace(/(מדובב(ת|ים)?|ב?דיבוב)(\s+(ל|ב)?עברי(ת)?)?/g," ").trim();
  const ser=()=>el("f_kind").value==="series"?el("f_series").value.trim():"";
  const name=()=>ser()||el("f_title").value.trim();
  function make(x){
    if(!x||!latin(x.en_title)) return "";
    const s=ser(), self=typeof editingId!=="undefined"?String(editingId||""):"";
    const base=slug(x.en_title)+(isDub(name())?"-dubbed":"");
    const used=new Set(movies.filter(m=>m.custom_slug&&String(m.id)!==self&&!(s&&m.series_name===s)).map(m=>String(m.custom_slug).toLowerCase()));
    const y=x.year||el("f_year").value;
    return [base,y?base+"-"+y:"",base+"-"+x.tmdb_id].find(c=>c.length>1&&!RES.has(c)&&!used.has(c))||"";
  }
  function fill(x){
    const f=el("f_slug"); if(f.value.trim()) return;
    const s=ser(), sib=s&&movies.find(m=>m.series_name===s&&m.custom_slug);   /* לסדרה קיימת: הכתובת שלה */
    const v=sib?sib.custom_slug:make(x); if(!v) return;
    f.value=v; f.dispatchEvent(new Event("input"));
  }
  async function find(){                            /* לא נבחר TMDB: ממלאים רק בהתאמה מדויקת אחת */
    const n=bare(name()), tv=el("f_kind").value==="series", y=Number(el("f_year").value)||0; if(!n) return null;
    const ctl=new AbortController(), to=setTimeout(()=>ctl.abort(),8000);
    try{
      const d=await (await fetch("/admin/tmdb?q="+encodeURIComponent(n),{signal:ctl.signal})).json();
      let r=(d.results||[]).filter(x=>(x.type==="tv")===tv && [x.title,x.en_title,x.original].some(t=>key(t)===key(n)));
      if(y&&!tv) r=r.filter(x=>Math.abs(Number(x.year)-y)<=1);
      return r.length===1?r[0]:null;
    }catch(e){ return null; } finally{ clearTimeout(to); }
  }
  window.addEventListener("load",()=>{
    const wrap=(fn,after)=>{ const o=window[fn]; if(typeof o!=="function") return;
      window[fn]=function(...a){ const r=o.apply(this,a); after(a,r); return r; }; };
    wrap("pickTmdb",a=>{ pick=window["_t"+a[0]]||null; if(pick) fill(pick); });
    ["startEdit","openAdd","clearForm"].forEach(f=>wrap(f,()=>{ pick=null; }));
    wrap("buildEntry",(a,e)=>{ if(!e||!pick) return;
      if(latin(pick.en_title)) e.en_title=pick.en_title;
      if(pick.backdrop) e.backdrop_url=pick.backdrop;
      if(pick.tmdb_id&&!e.tmdb_id) e.tmdb_id=pick.tmdb_id; });
    const save=window.saveItem; let busy=false;
    if(typeof save==="function") window.saveItem=async function(...a){
      if(busy) return; busy=true;
      try{
        if(el("f_title").value.trim()&&el("f_video").value.trim()&&!el("f_slug").value.trim()&&el("f_category").value!=="שידורים חיים"){
          fill(pick);
          if(!el("f_slug").value.trim()&&!pick){ el("addMsg").textContent="מחפש שם באנגלית…"; const x=await find(); if(x){ pick=x; fill(x); } }
        }
        return await save.apply(this,a);
      } finally{ busy=false; }
    };
  });
})();
</script>''' + END + "\n"
s = open(P, encoding="utf-8").read()
on, rev = TAG in s, "--revert" in sys.argv
if "--check" in sys.argv: print("מוחל" if on else "לא מוחל"); sys.exit(0 if on else 1)
if on != rev: print("✅ כבר במצב הזה"); sys.exit(0)
if rev:
    i = s.index(TAG); s = s[:i] + s[s.index(END, i) + len(END) + 1:]
else:
    miss = [x for x in ('id="f_slug"', "function pickTmdb(", "function saveItem(", "function buildEntry(", A) if x not in s]
    if miss: sys.exit("❌ הפאנל שונה מהצפוי — לא נגעתי בכלום: " + ", ".join(miss))
    i = s.rindex(A); s = s[:i] + BLOCK + s[i:]
    shutil.copy2(P, P + ".bak_en_slug")
t = P + ".tmp_en"; open(t, "w", encoding="utf-8").write(s); shutil.copymode(P, t); os.replace(t, P)
print("↩️ הוסר" if rev else "✅ הפאנל ממלא כתובת באנגלית")
