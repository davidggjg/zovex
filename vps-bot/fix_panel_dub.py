#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: בחירת גרסה (מתורגם / מדובב) בהוספה ובעריכה, וכפתור "הוסף כמדובב" לסדרה שלמה בהעלאות.
# הבחירה נשמרת בשם ("… מדובב לעברית") — בלי שדה חדש, ולכן השרת, האתר והאפליקציה הקיימת לא מושפעים.
#   python3 fix_panel_dub.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
VER = "[dub.4]"
TAG = "<!-- [dub] -->"
END = "<!-- [/dub] -->"
NEED = ['id="f_kind"', 'id="f_series"', 'id="f_title"', 'id="f_slug"', 'id="seriesFields"', "function saveItem", "function startEdit"]
ADD = TAG + r'''
<script>
/* [dub.4] הכלל זהה ל-src/components/home/dubs.js באתר (test-panel-dub.mjs משווה ביניהם) */
const _DUB_L="[א-ת]", _DUB_SUF=" מדובב לעברית", _DUB_SLUG="-hebrew-dubbed";
const _DUB_RE=new RegExp(`(?<!${_DUB_L})(?:ב?דיבוב(?:\\s+(?:ל|ב)?עברי(?:ת)?)|מדובב(?:ת|ים)?(?:\\s+(?:ל|ב)?עברית)?)(?!${_DUB_L})`,"g");
const _DUB_SUB=new RegExp(`(?<!${_DUB_L})(?:(?:לא|כולל)\\s+)?(?:מתורגמ?ת?|מתורגם|תרגום\\s+מובנה)(?:\\s+(?:ל|ב)?עברית)?(?!${_DUB_L})`,"g");
const _DUB_NOT=new RegExp(`(?<!${_DUB_L})לא\\s+מדובב(?:ת|ים)?(?!${_DUB_L})`,"g");
function dubIs(n){ return String(n||"").replace(_DUB_NOT," ").search(_DUB_RE)!==-1; }
function dubKey(n){ return String(n||"").replace(_DUB_NOT," ").replace(_DUB_RE," ").replace(_DUB_SUB," ")
  .replace(/["'׳״`’]/g,"").replace(/[^\p{L}\p{N}]+/gu," ").trim().toLowerCase().replace(/\s+1$/,""); }
function dubBase(n){ return String(n||"").replace(_DUB_RE," ").replace(/[\u{1F1E6}-\u{1F1FF}]/gu,"")
  .replace(/\(\s*\)|\[\s*\]/g," ").replace(/\s+/g," ").replace(/[\s\-–—|·]+$/,"").trim(); }
function _dubYear(m){ return Number(String(m.year||"").slice(0,4))||0; }
function _dubTm(m){ const n=Number(m.tmdb_id); return n>0?n:0; }

let _dubOn=false, _dubMoved=false, _dubSkip=false;
const _dubEl=id=>document.getElementById(id);
const _dubSer=()=>_dubEl("f_kind").value==="series";
const _dubList=()=>(typeof movies!=="undefined"&&Array.isArray(movies))?movies:[];
const _dubSelf=()=>typeof editingId!=="undefined"?editingId:null;
const _dubEsc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

/* שם סדרה קיימת באתר בגרסה המבוקשת, אם יש */
function dubSeries(name,on){
  const k=dubKey(name); if(!k) return null;
  const hit=_dubList().find(m=>m.series_name&&dubIs(m.series_name)===on&&dubKey(m.series_name)===k);
  return hit?hit.series_name:null;
}
/* הגרסה השנייה של מה שבטופס: {ok,name} או {ok:false,why} או null */
function dubMate(){
  const L=_dubList();
  if(_dubSer()){ const n=dubSeries(_dubEl("f_series").value,!_dubOn); return n?{ok:true,name:n}:null; }
  const t=_dubEl("f_title").value, k=dubKey(t);
  let me={year:_dubEl("f_year").value}; try{ me=buildEntry(); }catch(_){}
  const c=L.filter(m=>!m.series_name&&!m.is_live&&String(m.id)!==String(_dubSelf()||"")&&dubIs(m.title)!==_dubOn);
  const tm=_dubTm(me); let hit=tm&&c.find(m=>_dubTm(m)===tm);
  if(hit) return {ok:true,name:hit.title};
  if(!k) return null;
  const same=c.filter(m=>dubKey(m.title)===k);
  hit=same.find(m=>{ if(tm&&_dubTm(m)) return false; const a=_dubYear(me),b=_dubYear(m); return !(a&&b)||Math.abs(a-b)<=1; });
  if(hit) return {ok:true,name:hit.title};
  return same.length?{ok:false,name:same[0].title,why:tm&&_dubTm(same[0])?"מזהה TMDB שונה":"השנה שונה ("+_dubYear(same[0])+")"}:null;
}
function _dubPaint(b,on){                 /* ✓ ומילוי רק בנבחר; השני רק מסגרת, כדי שלא ייראה כאילו הוא הנבחר */
  const t=b.dataset.t; b.setAttribute("aria-pressed",on); b.textContent=(on?"✓ ":"")+t;
  b.style.cssText="flex:1;border-radius:10px;padding:10px;font-weight:700;box-shadow:none;border:1.5px solid "+(on?"#0071e3":"#c7c7cc")+
    ";background:"+(on?"#0071e3":"transparent")+";color:"+(on?"#fff":"#6e6e73");
}
const _DUB_BTNS=(fn)=>[["0","מתורגם / רגיל"],["1","מדובב"]].map(([v,t])=>'<button type="button" data-v="'+v+'" data-t="'+t+'" onclick="'+fn+'('+(v==="1")+')"></button>').join("");
function dubShow(){
  const box=_dubEl("dubBox"); if(!box) return;
  box.querySelectorAll("button").forEach(b=>{ const on=(b.dataset.v==="1")===_dubOn;
    _dubPaint(b,on); });
  const h=_dubEl("dubHint"), named=(_dubSer()?_dubEl("f_series"):_dubEl("f_title")).value.trim();
  let t="";
  if(named){
    const m=dubMate(), other=_dubOn?"מתורגמת":"מדובבת";
    if(m&&m.ok) t='<span style="color:#0a8f5a">✅ יתחבר ל«'+_dubEsc(m.name)+'» — באתר יופיע בורר מתורגם / מדובב</span>'+
      (_dubOn&&_dubSer()?'<br><span class="muted">יישמר בשם «'+_dubEsc(_dubEl("f_series").value.trim())+'»</span>':"");
    else if(m) t='<span style="color:#b26a00">⚠️ יש «'+_dubEsc(m.name)+'», אבל '+m.why+' ולכן לא יתחבר</span>';
    else if(_dubOn) t='<span style="color:#b26a00">אין עדיין גרסה '+other+' באתר. יוצג לבד, ויתחבר כשתוסיף אותה</span>';
    if(_dubMoved&&_dubSelf()&&_dubSer()) t+='<br><span class="muted">רק הפרק הזה עובר גרסה. לכל הסדרה: ניהול ← ✏️ שם</span>';
  }
  h.innerHTML=t;
}
function _dubNext(name,season){ return 1+Math.max(0,..._dubList().filter(m=>m.series_name===name&&(m.season_number||1)==season).map(m=>m.episode_number||0)); }
/* החיפוש מעל הרשימה מסנן אותה, ואז השם אולי לא נמצא בה — מוסיפים אותו לפני הבחירה */
function _dubExisting(n){
  const sel=_dubEl("f_existing");
  if(n&&![...sel.options].some(o=>o.value===n)){ const o=document.createElement("option"); o.value=n; o.textContent=n; sel.insertBefore(o,sel.options[1]||null); }
  sel.value=n;
}
/* מעדכן את הטופס לגרסה שנבחרה. בטוח להפעלה חוזרת: פעם שנייה לא משנה כלום */
function dubApply(on){
  _dubOn=on;
  const ser=_dubSer(), inp=_dubEl(ser?"f_series":"f_title"), old=inp.value.trim();
  if(old&&dubBase(old)&&dubIs(old)!==on){
    const known=ser?dubSeries(old,on):null;
    const now=known||(on?dubBase(old)+_DUB_SUF:dubBase(old));
    const slug=_dubEl("f_slug"), ttl=_dubEl("f_title");
    if(ser&&dubKey(ttl.value)===dubKey(old)) ttl.value=now;
    inp.value=now;
    if(known){ slug.value=(_dubList().find(m=>m.series_name===known&&m.custom_slug)||{}).custom_slug||""; }
    else if(slug.value.trim()){
      const s=slug.value.trim();
      const busy=v=>_dubList().some(m=>m.custom_slug===v&&String(m.id)!==String(_dubSelf()||"")&&m.series_name!==now);
      if(on&&busy(s)) slug.value=s+_DUB_SLUG;
      else if(!on&&s.endsWith(_DUB_SLUG)&&!busy(s.slice(0,-_DUB_SLUG.length))) slug.value=s.slice(0,-_DUB_SLUG.length);
    }
    if(ser){
      /* אין עדיין סדרה מדובבת באתר: הרשימה נשארת על הסדרה שנבחרה. קפיצה ל"סדרה חדשה" נראתה כאילו הבחירה לא נקלטה */
      _dubExisting(known||dubSeries(old,!on)||"");
      const ep=_dubEl("f_episode"), se=parseInt(_dubEl("f_season").value)||1;
      if(!_dubSelf()&&ep.value&&Number(ep.value)===_dubNext(old,se)) ep.value=_dubNext(now,se);
    }
    if(typeof slugCheck==="function") slugCheck();
    if(typeof dupShow==="function") dupShow();
  }
  dubShow();
}
function dubPick(on){ _dubMoved=true; dubApply(on); }
function _dubSync(keep){                 /* keep: בחירה שכבר נעשתה נשארת גם כשהשם החדש בלי "מדובב" */
  const n=(_dubSer()?_dubEl("f_series"):_dubEl("f_title")).value;
  dubApply(dubIs(n)||(!!keep&&_dubOn));
}
/* אזהרת הכפילות של הטופס: אם זה אותו פרק/סרט שכבר קיים כרגיל — כפתור אחד הופך אותו לדיבוב שלו */
function _dubDupUi(d){
  const h=_dubEl("dupHint"), t=_dubEl("tmdbRes"), vid=_dubEl("f_video").value.trim();
  /* mousedown: יציאה משדה מציירת את האזהרה מחדש, ו-click על כפתור שהוחלף הולך לאיבוד */
  if(h&&!_dubOn&&!_dubEl("dubFromDup")&&h.firstChild&&d.some(x=>!(vid&&x.m.video_url===vid)))
    h.insertAdjacentHTML("beforeend",'<button type="button" id="dubFromDup" onmousedown="event.preventDefault();dubPick(true)" onclick="dubPick(true)" style="width:100%;margin-top:8px">🎙 זה הדיבוב שלו — העבר למדובב</button>');
  /* התיבה שליד חיפוש TMDB: מה שקיים בגרסה השנייה הוא הזוג, לא כפילות */
  const x=typeof _zvTmdb!=="undefined"&&_zvTmdb, box=t&&t.querySelector('div[style*="fff4e5"]');
  if(box&&x) box.style.display=_dubList().some(m=>m.tmdb_id&&String(m.tmdb_id)===String(x.id)&&dubIs(m.series_name||m.title)===_dubOn)?"":"none";
}
/* העלאות: מכניס פרקים ממתינים כגרסה המדובבת של src. פוסטר, תקציר וקטגוריה — מהסדרה שכבר באתר */
async function _dubAddTo(name,src){
  const to=dubSeries(src,true)||dubBase(src)+_DUB_SUF, L=_dubList();
  const own=L.filter(m=>m.series_name===to), reg=L.filter(m=>m.series_name===dubSeries(src,false));
  const get=k=>((own.find(m=>m[k])||reg.find(m=>m[k]))||{})[k];
  let slug=(own.find(m=>m.custom_slug)||{}).custom_slug||null;
  if(!slug&&!own.length){ const s=(reg.find(m=>m.custom_slug)||{}).custom_slug; if(s&&!L.some(m=>m.custom_slug===s+_DUB_SLUG)) slug=s+_DUB_SLUG; }
  const ups=_uploads.filter(u=>((u.media_kind==="tv")||!!u.series_name)&&(u.series_name||u.title||"סדרה")===name);
  const items=ups.map(u=>{ const vid=(u.video_url||"").trim(), info=extractVideoInfo(vid);
    return { id:crypto.randomUUID(), created_date:new Date().toISOString(), title:to, year:get("year")||(u.year?parseInt(u.year):null),
      category:get("category")||u.category||"סדרות", description:get("description")||u.description||"",
      type:info.type, video_id:info.video_id, video_url:vid, thumbnail_url:get("thumbnail_url")||u.thumbnail_url||"",
      custom_slug:slug, series_name:to, season_number:u.season_number||1, episode_number:u.episode_number||null, episode_title:"" }; });
  if(!items.length||!(await mutate({upsert:items}))) return 0;
  try{ await fetch("/uploads/clear",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({password:PASS, channel_msg_ids:ups.map(u=>u.channel_msg_id).filter(x=>x!=null)})}); }catch{}
  await loadUploads();
  alert(`נוספו ${items.length} פרקים → «${to}» ✓`);
  return items.length;
}
async function addSeriesDub(gi){
  const name=_serGroups[gi]; if(!name) return;
  if(window.__zvSmartUploads){ await addSeriesUploads(gi); dubDialog(true); return; }
  const q=`להוסיף את הפרקים של «${name}» כגרסה מדובבת?`;
  if(await (window.zvConfirm?zvConfirm(q):confirm(q))) await _dubAddTo(name,name);
}
/* חלון ההעלאות החכמות: בורר גרסה, רגיל כברירת מחדל */
function dubDialog(on){
  const ov=[...document.querySelectorAll(".zvov")].pop(); if(!ov) return;
  ov._dub=on;
  ov.querySelectorAll(".dubDlg button").forEach(b=>_dubPaint(b,(b.dataset.v==="1")===on));
  const cards=[...ov.querySelectorAll('[data-k="ex"] .zvcard')], nm=c=>c.querySelector(".n").textContent;
  const pair=c=>cards.some(o=>o!==c&&dubIs(nm(o))!==dubIs(nm(c))&&dubKey(nm(o))===dubKey(nm(c)));
  /* רגיל: רק סדרות רגילות. מדובב: כל סדרה פעם אחת, והלחיצה מכניסה לגרסה המדובבת שלה */
  cards.forEach(c=>{ c.style.display=dubIs(nm(c))&&(!on||pair(c))?"none":""; });
  const sec=ov.querySelector(".zvsec"); if(sec&&cards.length) sec.textContent=on?"הדיבוב של איזו סדרה?":"נראה שזו הסדרה שכבר באתר";
}
function _dubDialogInit(name){
  const ov=[...document.querySelectorAll(".zvov")].pop(); if(!ov||ov._dub!==undefined) return;
  const d=document.createElement("div"); d.className="dubDlg"; d.style.cssText="display:flex;gap:8px;margin-bottom:6px";
  d.innerHTML=_DUB_BTNS("dubDialog"); ov.querySelector(".zvsub").after(d);
  ov.addEventListener("click",async e=>{                    /* capture: לפני הלחיצה המקורית של החלון */
    if(!ov._dub) return;
    const c=e.target.closest('[data-k="ex"] .zvcard');
    if(c){ e.stopPropagation(); e.preventDefault(); ov.querySelectorAll("button").forEach(b=>b.disabled=true);
      if(await _dubAddTo(name,c.querySelector(".n").textContent)) ov.remove();
      else ov.querySelectorAll("button").forEach(b=>b.disabled=false);
      return; }
    if(e.target.closest("#zvNew")){ const i=ov.querySelector("#zvName"); if(i.value.trim()&&!dubIs(i.value)) i.value=dubSeries(i.value,true)||dubBase(i.value)+_DUB_SUF; }
  },true);
  dubDialog(dubIs(name));
}
function _dubUploadButtons(){
  document.querySelectorAll('[onclick^="addSeriesUploads("]').forEach(b=>{
    if(b.parentNode.querySelector(".dubUp")) return;
    const gi=parseInt(b.getAttribute("onclick").replace(/\D+/,"")); if(isNaN(gi)||dubIs(_serGroups[gi])) return;
    const n=b.cloneNode(false); n.className=b.className+" dubUp"; n.removeAttribute("id"); n.style.background="#5e5ce6";
    n.setAttribute("onclick","addSeriesDub("+gi+")"); n.textContent="🎙 הוסף כמדובב"; b.after(n);
    /* התווית "נראה כמו" לא מציעה מדובב להעלאה רגילה */
    const chip=b.closest(".head")?.querySelector(".zvchip"), c=window.zvSeriesCandidates&&zvSeriesCandidates(_serGroups[gi]);
    if(chip&&c&&c[0]&&dubIs(c[0].name)){ const g=c.find(x=>!dubIs(x.name)); if(g) chip.textContent="🔗 נראה כמו: "+g.name; }
  });
}
/* ניהול תוכן: סדרה שיש לה דיבוב היא כרטיס אחד, והפרקים המדובבים בתוכו */
function _dubManage(){
  const cards=[...document.querySelectorAll("#manageList > .ser")], t=c=>c.querySelector(".head .t"), by=new Map();
  cards.forEach(c=>{ const n=t(c).textContent; if(!dubIs(n)) by.set(dubKey(n),c); });
  cards.forEach(c=>{
    const n=t(c).textContent, main=dubIs(n)&&by.get(dubKey(n)); if(!main||main.dataset.dub) return;
    const body=main.querySelector(":scope > .head + div"), p1=main.querySelector(".head .pill"), p2=c.querySelector(".head .pill"); if(!body||!p1||!p2) return;
    main.dataset.dub="1";
    const q=p=>parseInt(p.textContent)||0, a=q(p1), b=q(p2);
    p1.textContent="מתורגם "+a+" · מדובב "+b; p2.textContent=b+" פרקים";
    t(c).textContent="🎙 מדובב"; t(c).title=n; c.querySelector(".head img")?.remove();
    const h=document.createElement("div"); h.className="muted"; h.style.cssText="margin:6px 0 2px;font-weight:700"; h.textContent="מתורגם / רגיל"; body.prepend(h);
    c.style.marginTop="10px"; body.append(c);
  });
}
window.addEventListener("load",()=>{
  const kind=_dubEl("f_kind"), box=document.createElement("div"); box.id="dubBox";
  box.innerHTML='<label>גרסה</label><div style="display:flex;gap:8px;margin-bottom:6px">'+
    _DUB_BTNS("dubPick")+
    '</div><div id="dubHint" style="font-size:12.5px;line-height:1.5;margin-bottom:8px"></div>';
  _dubEl("seriesFields").before(box);      /* אחרי הבורר המעוצב של סוג התוכן, לא בינו לבין הכותרת שלו */
  const wrap=(fn,after)=>{ const o=window[fn]; if(typeof o!=="function") return;
    window[fn]=function(...a){ const r=o.apply(this,a); if(r&&typeof r.then==="function") r.then(()=>after(),()=>{}); else after(); return r; }; };
  wrap("clearForm",()=>{ _dubMoved=false; _dubSync(false); });
  wrap("startEdit",()=>{ _dubMoved=false; _dubSync(false); });
  wrap("useUpload",()=>_dubSync(false));
  wrap("pickExisting",()=>_dubSync(true));
  wrap("pickTmdb",()=>_dubSync(true));
  wrap("renderManage",_dubManage);
  wrap("loadUploads",_dubUploadButtons);
  if(window.__zvSmartUploads){ const o=window.addSeriesUploads;
    window.addSeriesUploads=async function(gi){ await o.call(this,gi); _dubDialogInit(_serGroups[gi]); }; }
  ["f_title","f_series","f_year"].forEach(id=>_dubEl(id).addEventListener("input",()=>{
    const n=(_dubSer()?_dubEl("f_series"):_dubEl("f_title")).value; if(dubIs(n)) _dubOn=true; dubShow(); }));
  kind.addEventListener("change",()=>_dubSync(true));
  /* אותו TMDB בגרסה השנייה הוא הזוג שרוצים, לא כפילות */
  if(typeof window.dupFind==="function"){ const o=window.dupFind, sh=window.dupShow;
    window.dupFind=function(...a){ if(_dubSkip) return []; const vid=_dubEl("f_video").value.trim();
      return o.apply(this,a).filter(x=>(vid&&x.m.video_url===vid)||dubIs(x.m.series_name||x.m.title)===_dubOn); };
    window.dupShow=function(...a){ const d=sh.apply(this,a); _dubDupUi(d); return d; };
    /* בדיקת הכפילות רשומה ישירות על השדות, ולכן ההשלמה שלנו רשומה אחריה */
    ["f_title","f_year","f_video","f_series","f_kind","f_season","f_episode"].forEach(id=>["input","change"].forEach(ev=>_dubEl(id).addEventListener(ev,()=>_dubDupUi(dupFind())))); }
  const save=window.saveItem;
  window.saveItem=async function(...a){
    if(_dubOn) dubApply(true);
    const d=typeof dupFind==="function"?dupFind():[];
    if(d.length){                         /* שאלה בחלון של הפאנל: חלון הדפדפן נחסם בחלק מהטלפונים ואז השמירה פשוט לא קורית */
      const q="כבר קיים באתר:\n"+d.map(x=>"• "+(x.m.series_name||x.m.title)+" — "+x.why).join("\n")+
        (_dubOn?"":"\n\nאם זה הדיבוב שלו — בחר למעלה «מדובב».")+"\n\nלשמור בכל זאת?";
      if(!await (window.zvConfirm?zvConfirm(q):confirm(q))) return;
    }
    const was=_dubSelf(); _dubSkip=true;
    try{ return await save.apply(this,a); }
    finally{ _dubSkip=false;
      /* אחרי עריכה הפאנל השאיר את הטופס מלא, וההוספה הבאה התחילה מהפריט הקודם */
      if(was&&!_dubSelf()){ const m=_dubEl("addMsg"), h=m.innerHTML; clearForm(); m.innerHTML=h; } }
  };
  /* לשונית "הוספה" פותחת הוספה חדשה גם אם נשארה עריכה פתוחה */
  const tab=_dubEl("tab-add"); if(tab) tab.addEventListener("click",()=>{ if(_dubSelf()) openAdd(); });
  dubShow();
});
</script>''' + END + "\n"


def strip(s):
    i = s.index(TAG)
    j = s.index(END, i) + len(END)
    return s[:i] + s[j:].removeprefix("\n")


def main():
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        open(P, "w", encoding="utf-8").write(strip(s)); print("✓ הפאנל שוחזר"); return 0
    if VER in s:
        print("✓ בחירת הגרסה כבר בפאנל"); return 0
    if TAG in s:                                # גרסה קודמת — מחליפים
        s = strip(s)
    miss = [n for n in NEED if n not in s]
    if miss or "</body>" not in s:
        print("❌ הפאנל שונה ממה שציפיתי, לא נגעתי בו. חסר:", ", ".join(miss) or "</body>"); return 1
    i = s.rindex("</body>")                     # אחרון: עוטף גם את התוספות הקודמות
    out = s[:i] + ADD + s[i:]
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, P + ".bak_dub")
    open(P, "w", encoding="utf-8").write(out); print("✓ נוספה לפאנל בחירת גרסה: מתורגם / מדובב"); return 0


if __name__ == "__main__":
    sys.exit(main())
