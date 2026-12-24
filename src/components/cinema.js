// ── "מסך הקולנוע": קיר תמונות קעור, לפתיח ולמסך הכניסה ───────────────────────
//
// אותו קובץ בדיוק באתר ובאפליקציה. מחזיר דף HTML עצמאי שרץ ב-iframe / WebView.
//
// הקיר הוא פנים של כדור: כל שורה היא טבעת, והמצלמה עומדת קצת מאחורי המרכז,
// ולכן הצדדים קרובים וגדולים והאמצע רחוק. השורות נעות לכיוונים מנוגדים,
// ותמונות מתהפכות ומתחלפות מעצמן. באמצע יש הצללה, כדי שהלוגו יישאר נקי.
//
// בכל פריים משתנים רק חמישה transform (אחד לשורה), והכול על ה-GPU.
//
// posters — תמונות מהקטלוג. art — איורים מובנים, למקרה שעוד אין תמונות.

/** משך הפתיח, זהה לפתיח הקודם: 3920ms ואז 650ms של יציאה. */
export const INTRO_MS = 3920;
export const INTRO_OUT_MS = 650;

export function cinemaHtml({mode = 'intro', posters = [], art = [], logo = '', font = '', center = 0.45}) {
  const intro = mode === 'intro';
  const cfg = JSON.stringify({intro, posters, art, cy: center, ms: INTRO_MS, out: INTRO_OUT_MS})
    .replace(/</g, '\\u003c');
  return `<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no">
<style>
${font ? `@font-face{font-family:'Zv';src:url(${font}) format('woff');font-weight:300 800}` : ''}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;overflow:hidden;background:#050506}
#root{position:fixed;inset:0;overflow:hidden;background:#050506;transition:opacity ${INTRO_OUT_MS}ms ease;-webkit-user-select:none;user-select:none}
#root.out{opacity:0}
#cam{position:absolute;inset:0;transform-origin:50% ${center * 100}%;will-change:transform,opacity}
#eye{position:absolute;inset:0;overflow:hidden}
#scene,.row{position:absolute;left:50%;top:${center * 100}%;width:0;height:0;transform-style:preserve-3d}
.row{left:0;top:0;will-change:transform}
.t{position:absolute;overflow:hidden;background:#15161a;backface-visibility:hidden}
.t div{position:absolute;inset:0;background-size:cover;background-position:center;transition:opacity .7s ease}
.t div.off{opacity:0}
.v{position:absolute;inset:0;pointer-events:none}
#edge{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
#logo{position:absolute;left:50%;top:${center * 100}%;transform:translate(-50%,-50%)}
#logo .in{position:relative}
#logo img{display:block;width:100%;height:auto}
#shine{position:absolute;inset:0;overflow:hidden;-webkit-mask-size:100% 100%;mask-size:100% 100%}
#shine i{position:absolute;top:-20%;bottom:-20%;width:34%;left:-60%;background:linear-gradient(90deg,transparent,rgba(255,255,255,.85),transparent);transform:skewX(-20deg)}
#halo,#flash{position:absolute;left:50%;top:${center * 100}%;border-radius:50%;opacity:0}
#halo{width:120vmin;height:86vmin;margin:-43vmin 0 0 -60vmin;background:radial-gradient(closest-side,rgba(224,16,25,.34),rgba(224,16,25,.10) 55%,transparent)}
#flash{width:130vmin;height:60vmin;margin:-30vmin 0 0 -65vmin;background:radial-gradient(closest-side,rgba(255,235,232,.95),rgba(255,70,60,.45) 30%,transparent 72%)}
#beam{position:absolute;left:-10%;right:-10%;top:${center * 100}%;height:3px;margin-top:-1px;opacity:0;background:linear-gradient(90deg,transparent,#E01019 28%,#FFD9D4 50%,#E01019 72%,transparent)}
#tag{position:absolute;left:0;right:0;text-align:center;direction:rtl;color:#F0F1F4;opacity:0;
  font:700 clamp(17px,5vmin,30px)/1.3 'Zv',Arial,sans-serif;letter-spacing:.4em;padding-right:.4em;text-shadow:0 2px 14px #000,0 0 26px rgba(224,16,25,.7)}
#skip{position:absolute;bottom:26px;left:50%;transform:translateX(-50%);color:#fff;font:700 13px 'Zv',Arial,sans-serif;opacity:.75;
  background:rgba(17,18,22,.6);border:1px solid rgba(255,255,255,.18);border-radius:999px;padding:10px 24px;direction:rtl}
@keyframes cam{0%{transform:scale(1.75);opacity:0}22%{opacity:1}100%{transform:none;opacity:1}}
@keyframes land{0%{opacity:0;transform:scale(2.5)}55%{opacity:1;transform:scale(.955)}78%{transform:scale(1.018)}100%{opacity:1;transform:none}}
@keyframes flash{0%{opacity:0;transform:scale(.3)}22%{opacity:1}100%{opacity:0;transform:scale(1.55)}}
@keyframes beam{0%{opacity:0;transform:scaleX(0)}25%{opacity:1;transform:none}100%{opacity:0;transform:scaleX(1.2) scaleY(.3)}}
@keyframes halo{0%{opacity:0}30%{opacity:1}100%{opacity:.8}}
@keyframes tag{0%{opacity:0;letter-spacing:.8em;transform:translateY(8px)}100%{opacity:1;letter-spacing:.4em;transform:none}}
@keyframes shine{to{left:130%}}
@keyframes edge{0%{opacity:0}100%{opacity:1}}
.go #cam{animation:cam 1.5s cubic-bezier(.16,.84,.3,1) both}
.go #logo .in{animation:land .72s cubic-bezier(.2,.75,.25,1) 1.05s both}
.go #flash{animation:flash .75s ease-out 1.4s both}
.go #beam{animation:beam .95s cubic-bezier(.2,.8,.2,1) 1.4s both}
.go #halo{animation:halo 2.4s ease-out 1.42s both}
.go #tag{animation:tag .85s cubic-bezier(.2,.8,.3,1) 1.95s both}
.go #shine i{animation:shine .95s cubic-bezier(.45,0,.3,1) 2.55s both}
.go #focus{animation:edge .55s ease 1.1s both}
.go #edge{animation:edge .9s ease 1s both}
.out #cam{transition:transform ${INTRO_OUT_MS}ms cubic-bezier(.6,0,.9,.4);animation:none;transform:scale(1.5)}
.calm *{animation-duration:.01s!important;animation-delay:0s!important}
</style></head><body>
<div id="root">
  <div id="cam">
    <div id="eye"><div id="scene"></div></div>
    <svg id="edge" class="v"></svg>
    <div class="v" id="shade"></div>
  </div>
  ${intro ? '<div class="v" id="focus"></div>' : ''}
  ${intro ? `<div id="halo"></div><div id="flash"></div><div id="beam"></div>
  <div id="logo"><div class="in"><img id="lg" src="${logo}" alt="ZOVEX"><div id="shine"><i></i></div></div></div>
  <div id="tag">הבידור מתחיל</div>
  <div id="skip">דלג</div>` : ''}
</div>
<script>
(function(){
  var C=${cfg};
  var $=function(i){return document.getElementById(i)};
  var root=$('root'),scene=$('scene'),eye=$('eye');
  var calm=false;try{calm=matchMedia('(prefers-reduced-motion: reduce)').matches}catch(e){}
  var done=false;
  function post(m){try{window.ReactNativeWebView?window.ReactNativeWebView.postMessage(m):parent.postMessage(m,'*')}catch(e){}}
  function finish(){if(done)return;done=true;root.classList.add('out');setTimeout(function(){post('introDone')},C.out)}

  // ── התמונות ──────────────────────────────────────────────────────────────
  function mix(a){a=a.slice();for(var i=a.length-1;i>0;i--){var j=Math.random()*(i+1)|0,t=a[i];a[i]=a[j];a[j]=t}return a}
  var pool=mix(C.art),live=[],next=0,bag=[];
  function pick(){var src=live.length>=14?live:pool.concat(live);if(next>=bag.length||bag.n!==src.length){bag=mix(src);bag.n=src.length;next=0}return bag[next++]||''}
  // לא אותה תמונה פעמיים באותה שורה או ליד
  function fresh(){for(var i=0,s='';i<9;i++){s=pick();var hit=false;for(var j=0;j<tiles.length;j++)if(tiles[j].src===s&&(live.length>=14||i<5&&tiles[j].row===cur)){hit=true;break}if(!hit)break}return s}
  var cur=null;
  function url(u){return 'url("'+String(u).replace(/["\\\\\\n]/g,'')+'")'}
  mix(C.posters).forEach(function(u){
    if(u.slice(0,5)==='data:'){live.push(u);return}
    var i=new Image();i.onload=function(){if(i.naturalWidth>40){live.push(u);if(live.length>=14||live.length===C.posters.length)hurry=tiles.length}};i.src=u;
  });
  var tiles=[],rows=[],hurry=0;
  function paint(t,src){t.src=src;t.a.style.backgroundImage=url(src)}
  function swap(t){
    cur=t.row;var s=fresh();if(!s||s===t.src)return;
    var im=new Image();im.onload=function(){
      t.b.style.backgroundImage=url(s);t.b.classList.remove('off');t.a.classList.add('off');
      var x=t.a;t.a=t.b;t.b=x;t.src=s;
    };im.src=s;
  }

  // ── הבנייה ───────────────────────────────────────────────────────────────
  var W,H,R,P,back,CY;
  function build(){
    W=innerWidth;H=innerHeight;CY=H*C.cy;
    var m=Math.min(W,H),land=W>H;
    var tw=Math.round(Math.max(84,Math.min(land?m*.27:m*.285,190))),th=Math.round(tw*1.5),gap=Math.round(tw*.085);
    var N=5;
    R=(th+gap)*N/(land?1.95:1.75);P=R*(land?1.0:C.intro?.86:.74);back=R*.34;
    eye.style.perspective=P+'px';eye.style.perspectiveOrigin='50% '+(C.cy*100)+'%';
    scene.style.transform='translateZ('+(P-back)+'px)';
    scene.textContent='';tiles=[];rows=[];
    for(var r=0;r<N;r++){
      var b=(r-(N-1)/2)*(th+gap)/R,Rb=R*Math.cos(b),s=(tw+gap)/Rb;
      var n=Math.ceil(2*1.32/s)+1;
      var el=document.createElement('div');el.className='row';
      var row={el:el,y:R*Math.sin(b),b:b,Rb:Rb,s:s,n:n,ph:Math.random()*s,dir:r%2?1:-1,sp:1+((r*37)%5)*.09,t:[]};
      for(var k=0;k<n;k++){
        var d=document.createElement('div');d.className='t';
        d.style.cssText='width:'+tw+'px;height:'+th+'px;left:'+(-tw/2)+'px;top:'+(-th/2)+'px;border-radius:'+Math.round(tw*.1)+'px';
        var a=document.createElement('div'),c=document.createElement('div');c.className='off';d.appendChild(a);d.appendChild(c);
        var t={el:d,a:a,b:c,k:k-(n-1)/2,row:row};cur=row;paint(t,fresh());place(t);el.appendChild(d);row.t.push(t);tiles.push(t);
      }
      scene.appendChild(el);rows.push(row);
    }
    edge(th,gap,N);shade();logoSize();
  }
  function place(t){var r=t.row;t.el.style.transform='rotateY('+(t.k*r.s)+'rad) translateZ('+(-r.Rb)+'px) rotateX('+(r.b)+'rad)'}
  function proj(a,b){var z=R*Math.cos(b)*Math.cos(a)+back;return [W/2+P*R*Math.cos(b)*Math.sin(a)/z,CY+P*R*Math.sin(b)/z]}
  // שפת המסך: קו אור לאורך הקימור, למעלה ולמטה
  function edge(th,gap,N){
    var e=((N-1)/2*(th+gap)+th/2+gap*1.6)/R,o='';
    [-e,e].forEach(function(b){
      var d='';for(var a=-1.25;a<=1.251;a+=.05){var q=proj(a,b);d+=(d?'L':'M')+q[0].toFixed(1)+' '+q[1].toFixed(1)}
      o+='<path d="'+d+'" fill="none" stroke="#E01019" stroke-opacity=".22" stroke-width="9"/><path d="'+d+'" fill="none" stroke="url(#g)" stroke-width="2.2"/>';
    });
    $('edge').innerHTML='<defs><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="'+W+'" y2="0"><stop offset="0" stop-color="#7D1016"/><stop offset=".3" stop-color="#E01019"/><stop offset=".5" stop-color="#FF9A92"/><stop offset=".7" stop-color="#E01019"/><stop offset="1" stop-color="#2F5B8C"/></linearGradient></defs>'+o;
  }
  function shade(){
    var y=C.cy*100,w=Math.min(W*.98,H*.95),h=w*(C.intro?.62:.6);
    $('shade').style.background=
      'radial-gradient('+(w*.72)+'px '+(h*.72)+'px at 50% '+y+'%,rgba(5,5,6,.93) 0%,rgba(5,5,6,.84) 38%,rgba(5,5,6,.34) 74%,rgba(5,5,6,.06) 100%)'+
      ',linear-gradient(90deg,rgba(5,5,6,.35),transparent 14%,transparent 86%,rgba(5,5,6,.35))'+
      (C.intro?'':',linear-gradient(180deg,rgba(5,5,6,.3) 0%,transparent 10%,transparent '+(y+10)+'%,#050506 '+(y+30)+'%)');
  }
  function logoSize(){
    if(!C.intro)return;
    var w=Math.min(W*.86,H*.62,560);
    $('focus').style.background='radial-gradient('+(w*.9)+'px '+(w*.74)+'px at 50% '+(CY+w*.1)+'px,rgba(5,5,6,.9) 0%,rgba(5,5,6,.82) 48%,rgba(5,5,6,.4) 76%,transparent 100%)';$('logo').style.width=w+'px';
    $('tag').style.top=(CY+w*.42)+'px';
    var s=$('shine').style,u='url("'+$('lg').src+'")';s.webkitMaskImage=u;s.maskImage=u;
  }

  // ── התנועה ───────────────────────────────────────────────────────────────
  var T0=0,last=0,tick=0;
  function frame(now){
    if(!T0){T0=now;last=now}
    var dt=Math.min(50,now-last)/1000,t=(now-T0)/1000;last=now;
    // בפתיח: התחלה מהירה שנרגעת. במסך הכניסה: שיט איטי.
    var v=C.intro?.13+1.75*Math.exp(-t*2.1):.055;
    for(var i=0;i<rows.length;i++){
      var r=rows[i];r.ph+=v*r.dir*r.sp*dt;
      var lim=r.n/2*r.s;
      for(var j=0;j<r.t.length;j++){
        var q=r.t[j],a=q.k*r.s+r.ph;
        if(r.dir>0&&a>lim){q.k-=r.n;place(q);cur=r;paint(q,fresh())}
        else if(r.dir<0&&a<-lim){q.k+=r.n;place(q);cur=r;paint(q,fresh())}
      }
      r.el.style.transform='translateY('+r.y+'px) rotateY('+r.ph+'rad)';
    }
    tick-=dt;
    if(tick<=0&&tiles.length&&!calm){
      if(hurry>0){tick=.05;swap(tiles[--hurry])}
      else{tick=C.intro?.34:1.15;swap(tiles[Math.random()*tiles.length|0])}
    }
    if(!calm||t<.1)requestAnimationFrame(frame);
  }
  build();
  if(calm)root.classList.add('calm');
  root.classList.add('go');
  requestAnimationFrame(frame);
  addEventListener('resize',build);
  // תמונות שנוספו אחרי שהדף עלה (מסך הכניסה)
  window.zvPosters=function(a){a.forEach(function(u){var i=new Image();i.onload=function(){live.push(u);if(live.length===14)hurry=tiles.length};i.src=u})};
  if(C.intro){root.addEventListener('click',finish);setTimeout(finish,calm?1400:C.ms)}
})();
</script></body></html>`;
}

/**
 * תמונות היום: ערבוב אקראי אחר בכל יום, פריט אחד לכל סדרה, בלי שידורים חיים.
 * המקור הוא הקטלוג שהשרת כבר שולח, ולכן אין צורך במפתח API במכשיר.
 */
export const wallDay = (d = new Date()) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;
export function pickDaily(movies, count = 30, day = wallDay()) {
  const seen = new Set();
  const list = [];
  (Array.isArray(movies) ? movies : []).forEach(m => {
    const url = m && !m.is_live && m.thumbnail_url;
    const key = m && (m.series_name || m.title || url);
    if (!url || !/^(https?:|\/)/.test(url) || seen.has(key) || seen.has(url)) return;
    seen.add(key); seen.add(url);
    list.push(url);
  });
  let h = 2166136261;
  for (let i = 0; i < day.length; i++) h = Math.imul(h ^ day.charCodeAt(i), 16777619);
  const rnd = () => {
    h = (h + 0x6D2B79F5) | 0;
    let x = Math.imul(h ^ (h >>> 15), 1 | h);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
  const n = Math.min(count, list.length);
  for (let i = 0; i < n; i++) {
    const j = i + Math.floor(rnd() * (list.length - i));
    [list[i], list[j]] = [list[j], list[i]];
  }
  // תמונה קטנה מספיקה לקיר, וחוסכת גלישה.
  return list.slice(0, n).map(u => u.replace(/(image\.tmdb\.org\/t\/p\/)[^/]+\//, '$1w185/'));
}
