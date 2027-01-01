#!/usr/bin/env python3
# ZOVEX · פאנל [en_slug]: כתובת ריקה מתמלאת לבד מהשם האנגלי של TMDB, ונשמרים גם התמונה הרחבה והשם האנגלי.
# גרסה 2: גם סדרות. בכל דרכי ההוספה (טופס, "הוסף סדרה שלמה", "אחד", "הוסף הכל") הכתובת היא השם האמיתי
# מ-TMDB ולא תעתיק של העברית. כשיש כמה אפשרויות נפתח חלון לבחירה. כתובת של סדרה קיימת לא משתנה.
#   python3 fix_panel_en_slug.py [admin.html] [--check|--revert]       אין צורך בהפעלה מחדש, רק לרענן את הפאנל
import os, shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
TAG, END = "<!-- [en_slug] -->", "<!-- [/en_slug] -->"
A = "</body></html>"
BLOCK = TAG + r'''<script>/* en_slug v2 */
(function(){
  let pick=null;                                   /* מה שנבחר ב-TMDB לפריט שבטופס */
  const el=id=>document.getElementById(id);
  const RES=new Set("search live admin panel stream watch api content cast fs vh vt vf assets uploads feedback debug index app legal privacy epg files".split(" "));
  const LET={"ı":"i","İ":"I","ø":"o","Ø":"O","æ":"ae","Æ":"Ae","œ":"oe","ł":"l","Ł":"L","đ":"d","ß":"ss","ð":"d","þ":"th"};
  const fold=s=>String(s||"").replace(/[ıİøØæÆœłŁđßðþ]/g,c=>LET[c]).normalize("NFKD").replace(/[\u0300-\u036f]/g,"");
  const slug=s=>fold(s).replace(/['’`]/g,"").replace(/&/g," and ").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-+|-+$/g,"").slice(0,60).replace(/-+$/,"");
  const latin=s=>!!slug(s) && !/[^\x00-\x7f]/.test((fold(s).match(/\p{L}/gu)||[]).join(""));
  const key=s=>fold(s).toLowerCase().replace(/["'׳״`’]/g,"").replace(/[^\p{L}\p{N}]+/gu," ").trim();
  const isDub=s=>/מדובב|דיבוב/.test(s||"");
  const bare=s=>String(s||"").replace(/(מדובב(ת|ים)?|ב?דיבוב)(\s+(ל|ב)?עברי(ת)?)?/g," ").replace(/[\s\-–]+עונה\s+\S+.*$/,"").trim();
  const ser=()=>el("f_kind").value==="series"?el("f_series").value.trim():"";
  const name=()=>ser()||el("f_title").value.trim();
  function make(x,s,full,year){
    if(!x||!latin(x.en_title)) return "";
    const self=typeof editingId!=="undefined"?String(editingId||""):"";
    const base=slug(x.en_title)+(isDub(full)?"-dubbed":"");
    const used=new Set(movies.filter(m=>m.custom_slug&&String(m.id)!==self&&!(s&&m.series_name===s)).map(m=>String(m.custom_slug).toLowerCase()));
    const y=x.year||year;
    return [base,y?base+"-"+y:"",x.tmdb_id?base+"-"+x.tmdb_id:""].find(c=>c.length>1&&!RES.has(c)&&!used.has(c))||"";
  }
  function fill(x){
    const f=el("f_slug"); if(f.value.trim()) return;
    const s=ser(), sib=s&&movies.find(m=>m.series_name===s&&m.custom_slug);   /* לסדרה קיימת: הכתובת שלה */
    const v=sib?sib.custom_slug:make(x,s,name(),el("f_year").value); if(!v) return;
    f.value=v; f.dispatchEvent(new Event("input"));
  }
  async function search(n){
    const ctl=new AbortController(), to=setTimeout(()=>ctl.abort(),8000);
    try{ const r=await fetch("/admin/tmdb?q="+encodeURIComponent(n),{signal:ctl.signal}); return (await r.json()).results||[]; }
    catch(e){ return []; } finally{ clearTimeout(to); }
  }
  const same=(x,n)=>[x.title,x.en_title,x.original].some(t=>key(t)===key(n));
  async function find(){                            /* סרט שלא נבחר ב-TMDB: רק התאמה מדויקת אחת */
    const n=bare(name()), y=Number(el("f_year").value)||0; if(!n) return null;
    let r=(await search(n)).filter(x=>x.type==="movie"&&same(x,n));
    if(y) r=r.filter(x=>Math.abs(Number(x.year)-y)<=1);
    return r.length===1?r[0]:null;
  }
  /* סדרה: התאמה ודאית אחת נלקחת לבד, אחרת שואלים. השנה בטופס היא לפעמים של העונה ולא של הסדרה. */
  const skipped=new Set();
  async function findTv(full,year){
    const n=bare(full), y=Number(year)||0; if(!n||skipped.has(full)) return null;
    const all=(await search(n)).filter(x=>x.type==="tv"), ex=all.filter(x=>same(x,n)&&latin(x.en_title));
    const near=y?ex.filter(x=>Math.abs(Number(x.year)-y)<=1):[];
    if(near.length===1) return near[0];
    if(ex.length===1&&(!y||Number(ex[0].year)<=y)) return ex[0];
    return all.length?ask(full,all):null;
  }
  function ask(full,list){                         /* {en_title,…} או null */
    return new Promise(done=>{
      const old=document.activeElement, d=document.createElement("div"); d.id="enPick";
      d.setAttribute("role","dialog"); d.setAttribute("aria-modal","true"); d.setAttribute("aria-label","שם הסדרה באנגלית");
      d.style.cssText="position:fixed;inset:0;z-index:120;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center;padding:16px;direction:rtl";
      d.innerHTML='<div style="background:#fff;color:#1d1d1f;border-radius:18px;padding:18px;width:100%;max-width:440px;max-height:86vh;overflow:auto">'
        +'<div style="font-weight:800;font-size:17px">איזו סדרה זו?</div><div style="font-size:13px;color:#6e6e73;margin:4px 0 12px"></div><div class="l"></div>'
        +'<input dir="ltr" placeholder="או כתוב את השם באנגלית" aria-label="שם באנגלית" style="margin-top:10px"><div style="display:flex;gap:8px;margin-top:10px"><button type="button" class="sv" style="flex:1">שמור שם</button><button type="button" class="mini gray no" style="flex:1">דלג</button></div></div>';
      const box=d.firstChild, inp=box.querySelector("input"), end=v=>{ d.remove(); document.removeEventListener("keydown",esc,true); if(!v) skipped.add(full); if(old&&old.focus) old.focus(); done(v); };
      const esc=e=>{ if(e.key==="Escape"){ e.stopPropagation(); end(null); } };
      box.children[1].textContent="«"+full+"». השם באנגלית ישמש לכתובת של הסדרה.";
      list.forEach(x=>{ const b=document.createElement("button"); b.type="button"; b.className="opt"; const t=latin(x.en_title);
        b.style.cssText="display:flex;gap:12px;align-items:center;width:100%;text-align:right;background:#f5f5f7;color:#1d1d1f;border:0;border-radius:12px;padding:8px;margin:0 0 8px;min-height:64px;cursor:pointer";
        if(x.poster){ const i=document.createElement("img"); i.src=x.poster; i.alt=""; i.style.cssText="width:36px;height:52px;object-fit:cover;border-radius:6px;flex:none"; b.append(i); }
        const s=document.createElement("span"), u=document.createElement("b"), v=document.createElement("span");
        u.textContent=x.en_title||x.title; u.dir="auto"; u.style.display="block"; v.textContent=x.title+(x.year?" · "+x.year:""); v.style.cssText="font-size:12px;font-weight:400;color:#6e6e73";
        s.append(u,v); b.append(s); b.onclick=()=>{ if(t) end(x); else { inp.focus(); inp.placeholder="אין לה שם באנגלית. כתוב כאן"; d._x=x; } };
        box.querySelector(".l").append(b); });
      box.querySelector(".sv").onclick=()=>{ const v=inp.value.trim(); if(!v||!latin(v)){ inp.focus(); inp.style.borderColor="#ff3b30"; return; } end({...(d._x||{}),en_title:v}); };
      inp.onkeydown=e=>{ if(e.key==="Enter"){ e.preventDefault(); box.querySelector(".sv").click(); } };
      box.querySelector(".no").onclick=()=>end(null);
      document.addEventListener("keydown",esc,true); document.body.append(d); (box.querySelector(".opt")||inp).focus();
    });
  }
  /* אחרי הוספה מההעלאות: לכל סדרה שנוספו לה פרקים, הכתובת של הסדרה הקיימת, ואם אין, השם מ-TMDB */
  async function fixNew(before){
    const by={}; movies.forEach(m=>{ if(m.series_name&&!before.has(String(m.id))) (by[m.series_name]=by[m.series_name]||[]).push(m); });
    const ups=[], said=[];
    for(const n of Object.keys(by)){
      const old=movies.filter(m=>m.series_name===n&&before.has(String(m.id))), cnt={};
      old.forEach(m=>{ if(m.custom_slug) cnt[m.custom_slug]=(cnt[m.custom_slug]||0)+1; });
      let v=Object.keys(cnt).sort((a,b)=>cnt[b]-cnt[a])[0]||"", x=null;
      if(!v){ x=await findTv(n,(by[n].find(m=>m.year)||{}).year); v=make(x,n,n,""); if(v) said.push("«"+n+"» ← /"+v); }
      if(!v) continue;
      by[n].concat(x?old:[]).forEach(m=>{ const u={};
        if(m.custom_slug!==v) u.custom_slug=v;
        if(x){ if(!m.en_title) u.en_title=x.en_title; if(x.tmdb_id&&!m.tmdb_id) u.tmdb_id=x.tmdb_id; if(x.backdrop&&!m.backdrop_url) u.backdrop_url=x.backdrop; }
        if(Object.keys(u).length) ups.push({id:m.id,...u}); });
    }
    if(ups.length&&await mutate({upsert:ups})&&said.length) alert("הכתובת באנגלית נקבעה ✓\n"+said.join("\n"));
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
          if(!el("f_slug").value.trim()&&(!pick||ser())){
            el("addMsg").textContent="מחפש שם באנגלית…";
            const s=ser(), x=!s?await find():pick?await ask(s,[pick]):await findTv(s,el("f_year").value);
            if(x){ pick=x; fill(x); } el("addMsg").textContent="";
          }
        }
        return await save.apply(this,a);
      } finally{ busy=false; }
    };
    let depth=0;
    ["addSeriesUploads","mergeSelectedUploads","mergeUploads","addAllUploads"].forEach(f=>{ const o=window[f]; if(typeof o!=="function") return;
      window[f]=async function(...a){
        const before=!depth&&movies.length?new Set(movies.map(m=>String(m.id))):null; depth++;
        try{ return await o.apply(this,a); }
        finally{ depth--; if(before) try{ await fixNew(before); }catch(e){ console.error("en_slug",e); } }
      }; });
  });
})();
</script>''' + END + "\n"
s = open(P, encoding="utf-8").read()
PREV = P + ".en_slug_prev"                    # הבלוק שהיה לפני השדרוג, כדי ש---revert יחזיר אותו ולא ימחק אותו
i = s.find(TAG); j = s.find(END, i) + len(END) + 1 if i >= 0 else -1
on, rev = i >= 0 and s[i:j] == BLOCK, "--revert" in sys.argv
if "--check" in sys.argv: print("מוחל" if on else "מותקנת גרסה קודמת" if i >= 0 else "לא מוחל"); sys.exit(0 if on else 1)
if rev:
    if i < 0: print("✅ לא מותקן"); sys.exit(0)
    old = open(PREV, encoding="utf-8").read() if on and os.path.exists(PREV) else ""
    s = s[:i] + old + s[j:]
else:
    if on: print("✅ כבר במצב הזה"); sys.exit(0)
    miss = [x for x in ('id="f_slug"', "function pickTmdb(", "function saveItem(", "function buildEntry(", "function mutate(", "function mergeUploads(", A) if x not in s]
    if miss: sys.exit("❌ הפאנל שונה מהצפוי — לא נגעתי בכלום: " + ", ".join(miss))
    shutil.copy2(P, P + ".bak_en_slug")
    if i >= 0:
        open(PREV, "w", encoding="utf-8").write(s[i:j]); s = s[:i] + BLOCK + s[j:]
    else:
        if os.path.exists(PREV): os.remove(PREV)
        k = s.rindex(A); s = s[:k] + BLOCK + s[k:]
t = P + ".tmp_en"; open(t, "w", encoding="utf-8").write(s); shutil.copymode(P, t); os.replace(t, P)
print("↩️ חזר למה שהיה" if rev else "✅ הפאנל ממלא כתובת באנגלית, גם לסדרות")
