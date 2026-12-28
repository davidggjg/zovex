#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ZOVEX · פאנל: זיהוי כפילויות בהוספה/עריכה — אותו מזהה TMDB, אותו שם+שנה, או אותו קישור וידאו.
# מציג את הקיים עם קישור לדף שלו באתר, ובשמירה שואל "לשמור בכל זאת?". לא משנה שרת או אתר.
#   python3 fix_panel_dup_check.py [admin.html] [--check|--revert]
import shutil, sys
args = [a for a in sys.argv[1:] if not a.startswith("--")]
P = args[0] if args else "/opt/zovex-bot/admin.html"
mode = next((a for a in sys.argv[1:] if a.startswith("--")), "")
TAG = "<!-- [dup_check] -->"
END = "<!-- [/dup_check] -->"
A = '<div id="addMsg" class="ok"></div>'
ADD = TAG + r'''<div id="dupHint" style="font-size:13px;line-height:1.6;margin:8px 0"></div>
<script>
/* [dup_check] [dup_check.2] */
function _dupTypeOk(m,type){ return !type||(type==="tv")===!!m.series_name; }
function _dupEsc(s){ return String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])); }
function _dupNorm(s){ return String(s||"").toLowerCase().replace(/[\s\-_:–—'"`.,!?()\[\]]+/g," ").trim(); }
function _dupUrl(m){
  let s;
  if(m.custom_slug) s=m.custom_slug;
  else if(m.series_name) s=encodeURIComponent(m.series_name.replace(/ /g,"-"));
  else s=encodeURIComponent(String(m.title||"").replace(/ /g,"-"))+"-"+String(m.id||"").slice(0,6);
  return location.origin+"/"+s;
}
function dupFind(){
  if(typeof buildEntry!=="function") return [];
  let e; try{ e=buildEntry(); }catch(_){ return []; }
  const list=(typeof movies!=="undefined"&&Array.isArray(movies))?movies:[];
  const self=typeof editingId!=="undefined"?editingId:null;
  const ser=String(e.series_name||"").trim();
  const tm=e.tmdb_id||(typeof _zvTmdb!=="undefined"&&_zvTmdb?_zvTmdb.id:null);
  const tmType=e.tmdb_type||(typeof _zvTmdb!=="undefined"&&_zvTmdb?_zvTmdb.type:null);
  const t=_dupNorm(e.title), vid=String(e.video_url||"").trim();
  const seen=new Set(), out=[];
  for(const m of list){
    if(!m||String(m.id)===String(self||"")||m.category==="שידורים חיים") continue;
    const mser=String(m.series_name||"").trim();
    if(ser && mser===ser){                      /* פרק באותה סדרה: כפול רק אם אותו קישור או אותו פרק */
      const same=(vid&&m.video_url===vid)||((m.season_number||1)===(e.season_number||1)&&e.episode_number&&m.episode_number===e.episode_number);
      if(same) out.push({m,why:vid&&m.video_url===vid?"אותו קישור וידאו":"אותו פרק כבר קיים"});
      continue;
    }
    let why="";
    if(vid&&m.video_url===vid) why="אותו קישור וידאו";
    else if(tm&&m.tmdb_id&&String(m.tmdb_id)===String(tm)&&_dupTypeOk(m,tmType)) why="אותו מזהה TMDB ("+tm+")";
    else if(!ser&&!mser&&t&&_dupNorm(m.title)===t&&(!e.year||!m.year||String(e.year)===String(m.year))) why="אותו שם"+(e.year&&m.year?" ושנה":"");
    if(!why) continue;
    const key=mser||m.id; if(seen.has(key)) continue; seen.add(key);
    out.push({m,why});
    if(out.length>=4) break;
  }
  return out;
}
function dupShow(){
  const h=document.getElementById("dupHint"); if(!h) return [];
  const d=dupFind();
  const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  h.innerHTML=d.length?'<div style="background:#fff4e5;border:1px solid #ffb74d;border-radius:10px;padding:8px 10px;color:#8a4b00">⚠️ <b>כבר קיים באתר:</b><br>'+
    d.map(x=>{ const m=x.m, n=m.series_name?m.series_name+(m.episode_number?" · ע"+(m.season_number||1)+"פ"+m.episode_number:""):(m.title+(m.year?" ("+m.year+")":""));
      return '• <a href="'+esc(_dupUrl(m))+'" target="_blank" rel="noopener" style="color:#0071e3">'+esc(n)+'</a> <span style="opacity:.75">— '+esc(x.why)+'</span>'; }).join("<br>")+
    '<br><span style="opacity:.8">אפשר עדיין לשמור — תישאל לפני השמירה.</span></div>':"";
  return d;
}
function _dupTmdbExisting(x){
  const list=(typeof movies!=="undefined"&&Array.isArray(movies))?movies:[];
  return list.find(m=>m&&m.tmdb_id&&String(m.tmdb_id)===String(x.tmdb_id)&&_dupTypeOk(m,x.type)&&m.category!=="שידורים חיים");
}
function _dupLink(m){ return '<a href="'+_dupEsc(_dupUrl(m))+'" target="_blank" rel="noopener" style="color:#0071e3">'+_dupEsc(m.series_name||m.title)+'</a>'; }
function _dupMarkResults(){                     /* סימון ברשימת התוצאות של חיפוש TMDB */
  const box=document.getElementById("tmdbRes"); if(!box) return;
  box.querySelectorAll(".item").forEach((row,i)=>{
    const x=window["_t"+i]; if(!x||row.querySelector(".dupTag")) return;
    const m=_dupTmdbExisting(x); if(!m) return;
    const d=document.createElement("div"); d.className="dupTag";
    d.style.cssText="font-size:12px;color:#c0392b;font-weight:700;margin-top:2px";
    d.innerHTML="⚠️ כבר קיים באתר — "+_dupLink(m);
    (row.querySelector(".meta")||row).appendChild(d);
  });
}
window.addEventListener("load",()=>{
  const _dt=window.doTmdb;
  if(typeof _dt==="function") window.doTmdb=async function(...a){ const r=await _dt.apply(this,a); _dupMarkResults(); return r; };
  const _pk=window.pickTmdb;
  if(typeof _pk==="function") window.pickTmdb=function(...a){
    const r=_pk.apply(this,a);
    const x=window["_t"+a[0]], m=x&&_dupTmdbExisting(x), box=document.getElementById("tmdbRes");
    if(m&&box) box.insertAdjacentHTML("beforeend",'<div style="margin-top:6px;background:#fff4e5;border:1px solid #ffb74d;border-radius:10px;padding:8px 10px;color:#8a4b00;font-size:13px">⚠️ <b>כבר קיים באתר משהו עם מזהה TMDB '+_dupEsc(x.tmdb_id)+':</b> '+_dupLink(m)+"</div>");
    return r; };
  ["f_title","f_year","f_video","f_series","f_kind","f_season","f_episode"].forEach(id=>{ const el=document.getElementById(id);
    if(el){ el.addEventListener("input",dupShow); el.addEventListener("change",dupShow); } });
  ["pickTmdb","startEdit","openAdd","clearForm","pickExisting"].forEach(fn=>{ const o=window[fn]; if(typeof o!=="function") return;
    window[fn]=function(...a){ const r=o.apply(this,a); setTimeout(dupShow,0); return r; }; });
  const _save=window.saveItem;
  if(typeof _save==="function") window.saveItem=async function(...a){
    const d=dupShow();
    if(d.length){
      const names=d.map(x=>"• "+(x.m.series_name||x.m.title)+" — "+x.why).join("\n");
      if(!confirm("כבר קיים באתר:\n"+names+"\n\nלשמור בכל זאת?")) return;
    }
    const r=await _save.apply(this,a); setTimeout(dupShow,0); return r;
  };
});
</script>''' + END + A


def main():
    s = open(P, encoding="utf-8").read()
    if mode == "--revert":
        if TAG not in s:
            print("אין מה לשחזר"); return 0
        i = s.index(TAG); j = s.index(END, i) + len(END)
        open(P, "w", encoding="utf-8").write(s[:i] + s[j:]); print("✓ הפאנל שוחזר"); return 0
    if "[dup_check.2]" in s:
        print("✓ הפאנל כבר בודק כפילויות"); return 0
    if TAG in s:                                # גרסה קודמת — מחליפים
        i = s.index(TAG); j = s.index(END, i) + len(END)
        s = s[:i] + s[j:]
    assert s.count(A) == 1, "לא נמצא טופס ההוספה בפאנל"
    out = s.replace(A, ADD, 1)
    if mode == "--check":
        print("✓ בדיקת פאנל עברה"); return 0
    shutil.copy2(P, P + ".bak_dupcheck")
    open(P, "w", encoding="utf-8").write(out); print("✓ הפאנל מזהה עכשיו כפילויות"); return 0


if __name__ == "__main__":
    sys.exit(main())
