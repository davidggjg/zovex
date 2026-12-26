#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: בחירת גרסה (מתורגם / מדובב) בהוספה ובעריכה, וכפתור "הוסף כמדובב" לסדרה שלמה בהעלאות.
# הבחירה נשמרת בשם ("… מדובב לעברית") — בלי שדה חדש, ולכן השרת, האתר והאפליקציה הקיימת לא מושפעים.
#   python3 fix_panel_dub.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
VER = "[dub.1]"
TAG = "<!-- [dub] -->"
END = "<!-- [/dub] -->"
NEED = ['id="f_kind"', 'id="f_series"', 'id="f_title"', 'id="f_slug"', "function saveItem", "function startEdit"]
ADD = TAG + r'''
<script>
/* [dub.1] הכלל זהה ל-src/components/home/dubs.js באתר (test-panel-dub.mjs משווה ביניהם) */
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

let _dubOn=false, _dubMoved=false;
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
function dubShow(){
  const box=_dubEl("dubBox"); if(!box) return;
  box.querySelectorAll("button").forEach(b=>{ const on=(b.dataset.v==="1")===_dubOn;
    b.setAttribute("aria-pressed",on); b.style.background=on?"#0071e3":"#e9e9ee"; b.style.color=on?"#fff":"#333"; });
  const h=_dubEl("dubHint"), named=(_dubSer()?_dubEl("f_series"):_dubEl("f_title")).value.trim();
  let t="";
  if(named){
    const m=dubMate(), other=_dubOn?"מתורגמת":"מדובבת";
    if(m&&m.ok) t='<span style="color:#0a8f5a">✅ יתחבר ל«'+_dubEsc(m.name)+'» — באתר יופיע בורר מתורגם / מדובב</span>';
    else if(m) t='<span style="color:#b26a00">⚠️ יש «'+_dubEsc(m.name)+'», אבל '+m.why+' ולכן לא יתחבר</span>';
    else if(_dubOn) t='<span style="color:#b26a00">אין עדיין גרסה '+other+' באתר. יוצג לבד, ויתחבר כשתוסיף אותה</span>';
    if(_dubMoved&&_dubSelf()&&_dubSer()) t+='<br><span class="muted">רק הפרק הזה עובר גרסה. לכל הסדרה: ניהול ← ✏️ שם</span>';
  }
  h.innerHTML=t;
}
function _dubNext(name,season){ return 1+Math.max(0,..._dubList().filter(m=>m.series_name===name&&(m.season_number||1)==season).map(m=>m.episode_number||0)); }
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
      _dubEl("f_existing").value=known||"";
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
/* העלאות: כל פרקי הסדרה שממתינים נכנסים כגרסה מדובבת */
async function addSeriesDub(gi){
  const name=_serGroups[gi]; if(!name) return;
  const to=dubSeries(name,true)||dubBase(name)+_DUB_SUF, src=dubSeries(name,false);
  const orig=_dubList().find(m=>m.series_name===src&&m.thumbnail_url)||{};
  const list=_uploads, mine=list.filter(u=>((u.media_kind==="tv")||!!u.series_name)&&(u.series_name||u.title||"סדרה")===name);
  const back=mine.map(u=>({...u}));
  mine.forEach(u=>{ if(!u.title||dubKey(u.title)===dubKey(name)) u.title=to; u.series_name=to;
    if(!u.thumbnail_url) u.thumbnail_url=orig.thumbnail_url||""; if(!u.description) u.description=orig.description||"";
    if(!u.category&&orig.category) u.category=orig.category; });
  _serGroups[gi]=to;
  try{ await addSeriesUploads(gi); }
  finally{ if(_uploads===list){ mine.forEach((u,i)=>{ Object.keys(u).forEach(k=>delete u[k]); Object.assign(u,back[i]); }); _serGroups[gi]=name; } }
}
function _dubUploadButtons(){
  document.querySelectorAll('[onclick^="addSeriesUploads("]').forEach(b=>{
    if(b.parentNode.querySelector(".dubUp")) return;
    const gi=parseInt(b.getAttribute("onclick").replace(/\D+/,"")); if(isNaN(gi)||dubIs(_serGroups[gi])) return;
    const n=b.cloneNode(false); n.className=b.className+" dubUp"; n.removeAttribute("id"); n.style.background="#5e5ce6";
    n.setAttribute("onclick","addSeriesDub("+gi+")"); n.textContent="🎙 הוסף כמדובב"; b.after(n);
  });
}
window.addEventListener("load",()=>{
  const kind=_dubEl("f_kind"), box=document.createElement("div"); box.id="dubBox";
  box.innerHTML='<label>גרסה</label><div style="display:flex;gap:8px;margin-bottom:6px">'+
    [["0","מתורגם / רגיל"],["1","🎙 מדובב"]].map(([v,t])=>'<button type="button" data-v="'+v+'" onclick="dubPick('+(v==="1")+')" style="flex:1;border:0;border-radius:10px;padding:10px;font-weight:700">'+t+'</button>').join("")+
    '</div><div id="dubHint" style="font-size:12.5px;line-height:1.5;margin-bottom:8px"></div>';
  kind.after(box);
  const wrap=(fn,after)=>{ const o=window[fn]; if(typeof o!=="function") return;
    window[fn]=function(...a){ const r=o.apply(this,a); if(r&&typeof r.then==="function") r.then(()=>after(),()=>{}); else after(); return r; }; };
  wrap("clearForm",()=>{ _dubMoved=false; _dubSync(false); });
  wrap("startEdit",()=>{ _dubMoved=false; _dubSync(false); });
  wrap("useUpload",()=>_dubSync(false));
  wrap("pickExisting",()=>_dubSync(true));
  wrap("pickTmdb",()=>_dubSync(true));
  wrap("loadUploads",_dubUploadButtons);
  ["f_title","f_series","f_year"].forEach(id=>_dubEl(id).addEventListener("input",()=>{
    const n=(_dubSer()?_dubEl("f_series"):_dubEl("f_title")).value; if(dubIs(n)) _dubOn=true; dubShow(); }));
  kind.addEventListener("change",()=>_dubSync(true));
  /* אותו TMDB בגרסה השנייה הוא הזוג שרוצים, לא כפילות */
  if(typeof window.dupFind==="function"){ const o=window.dupFind;
    window.dupFind=function(...a){ const vid=_dubEl("f_video").value.trim();
      return o.apply(this,a).filter(x=>(vid&&x.m.video_url===vid)||dubIs(x.m.series_name||x.m.title)===_dubOn); }; }
  const save=window.saveItem;
  window.saveItem=async function(...a){ if(_dubOn) dubApply(true); return save.apply(this,a); };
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
