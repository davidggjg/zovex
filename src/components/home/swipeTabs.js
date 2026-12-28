// ─────────────────────────────────────────────────────────────────────────────
// מעבר בין הלשוניות בהחלקת אצבע.
//
// הלשונית השכנה היא הלשונית האמיתית: היא כבר בנויה, במקום הגלילה שלה, והיא
// נכנסת צמודה לאצבע. בשחרור שתיהן ממשיכות במהירות של האצבע ומאטות עד
// עצירה — רק transform, כלומר הכרטיס הגרפי בלבד — ואז הלשונית החדשה פשוט
// הופכת לנוכחית. שום דבר לא נבנה מול העיניים ואין פריים ריק.
//
// בעברית הלשונית הבאה יושבת משמאל, ולכן אצבע שנעה ימינה פותחת את הבאה.
//
// מה לא נחטף:
//   · גלילה למעלה ולמטה: נדרשת תנועה אופקית ברורה (פי 1.4).
//   · שורה שנגללת הצידה זזה קודם, ורק בקצה שלה ההחלקה עוברת ללשונית.
//   · הבאנר הראשי מחליף פריטים. רק בפריט הראשון, לכיוון שאין בו "קודם",
//     ההחלקה עוברת ללשונית.
//   · שדות טקסט, וידאו, וכל מה שמסומן data-noswipe.
//   · אצבע שנייה באמצע לא תוקעת את הדף: נספרת רק הראשונה.
//
// הקוד הזה עובד על ה-DOM ישירות ולא דרך state: מעבר דרך React היה מצייר
// את כל הקטלוג מחדש בכל פריים.
// ─────────────────────────────────────────────────────────────────────────────

const EASE = "cubic-bezier(.2,.9,.3,1)";
const EASE_OUT = "cubic-bezier(.25,.8,.25,1)";
const SKIP = "input, textarea, select, [contenteditable=true], video, canvas, iframe, [data-noswipe]";
export const TAB_EVENT = "zv:tab";

const still = () => { try { return matchMedia("(prefers-reduced-motion: reduce)").matches; } catch { return false; } };

export function createSwipeTabs(root, { getOrder, onSwipe }) {
  const box = {};                       // שם הלשונית → האלמנט שלה
  const y = {};                         // מקום הגלילה של כל לשונית
  let cur = null, nb = null, busy = false, lastDx = 0, s = null;
  const timers = new Set();
  const later = (f, ms) => { const t = setTimeout(() => { timers.delete(t); f(); }, ms); timers.add(t); return t; };
  const inner = (t) => box[t].firstElementChild;
  const nextTab = (step) => { const o = getOrder(), i = o.indexOf(cur); return i >= 0 ? o[i + step] || null : null; };
  const sideX = (dx) => (dx > 0 ? dx - innerWidth : dx + innerWidth);

  function hide(t) {
    const b = box[t]; if (!b) return;
    b.classList.add("off"); b.classList.remove("peek");
    b.style.transition = b.style.transform = b.style.willChange = "";
    inner(t).style.transform = y[t] ? `translateY(${-y[t]}px)` : "";
  }

  // הלשונית הנוכחית. נקרא מ-useLayoutEffect, כלומר לפני שהדפדפן מצייר.
  function show(t) {
    if (!box[t]) return;
    if (cur && cur !== t && box[cur] && !box[cur].classList.contains("off")) y[cur] = window.scrollY;
    if (cur === t && !box[t].classList.contains("off")) return;
    for (const k of Object.keys(box)) if (k !== t) hide(k);
    const b = box[t];
    b.classList.remove("off", "peek", "warm");
    b.style.transition = b.style.transform = b.style.willChange = "";
    inner(t).style.transform = "";
    cur = t; nb = null; lastDx = 0;
    window.scrollTo(0, y[t] || 0);
  }

  function attach(t, el) {
    if (!el) { delete box[t]; return; }
    if (box[t] === el) return;
    box[t] = el;
    if (t !== cur) {
      hide(t);
      // נשארת פרוסה לרגע (עדיין בלתי נראית), כדי שהתמונות ייטענו לפני ההחלקה הראשונה
      el.classList.add("warm"); later(() => el.classList.remove("warm"), 2500);
    }
  }

  function park(t) {
    const b = box[t]; if (!b) return;
    b.classList.remove("peek"); b.style.transition = b.style.transform = "";
    if (nb === t) nb = null;
  }
  function neighbour(t) {
    if (nb && nb !== t) park(nb);
    nb = t; box[t].classList.add("peek");
    return box[t];
  }

  function sideScroller(el) {
    for (; el && el !== root && el.nodeType === 1; el = el.parentElement) {
      if (el.hasAttribute("data-hero")) return el;
      if (el.scrollWidth > el.clientWidth + 2) {
        const ox = getComputedStyle(el).overflowX;
        if (ox === "auto" || ox === "scroll") return el;
      }
    }
    return null;
  }
  function canScroll(el, dx) {
    // הבאנר: ימינה מהפריט הראשון אין "קודם", וזה הקצה שלו
    if (el.hasAttribute("data-hero")) return !(dx > 0 && el.getAttribute("data-hero") === "0");
    const max = el.scrollWidth - el.clientWidth, rtl = getComputedStyle(el).direction === "rtl", x = el.scrollLeft;
    const lo = rtl ? -max : 0, hi = rtl ? 0 : max;
    return dx > 0 ? x > lo + 2 : x < hi - 2;
  }

  function follow(dx) {
    const c = box[cur]; if (!c) return;
    let to = dx ? nextTab(dx > 0 ? 1 : -1) : null;
    if (to && !box[to]) to = null;
    lastDx = dx;
    c.style.transition = "none"; c.style.willChange = dx ? "transform" : "";
    // בקצה הרשימה: התנגדות קלה במקום קיר
    c.style.transform = dx ? `translateX(${to ? dx : Math.sign(dx) * Math.min(48, Math.abs(dx) * 0.18)}px)` : "";
    if (!dx || !to || still()) { if (nb && nb !== to) park(nb); return; }
    const n = neighbour(to); n.style.transition = "none";
    n.style.transform = `translateX(${Math.round(sideX(dx))}px)`;
  }

  function go(step, vel) {
    const tab = nextTab(step); if (!tab || !box[tab]) return false;
    try { navigator.vibrate?.(5); } catch { /* אין רטט */ }
    const dir = step > 0 ? 1 : -1, w = innerWidth, c = box[cur];
    const from = lastDx && (lastDx > 0) === (dir > 0) ? lastDx : 0;
    const n = neighbour(tab);
    if (!from) { n.style.transition = "none"; n.style.transform = `translateX(${dir > 0 ? -w : w}px)`; void n.offsetWidth; }
    const ms = still() ? 0 : Math.round(Math.max(150, Math.min(300, Math.abs(dir * w - from) / Math.max(Math.abs(vel || 0), 1.5))));
    busy = true;
    // הסרגל התחתון מתעדכן ברגע ההרמה, לא בסוף התנועה
    window.dispatchEvent(new CustomEvent(TAB_EVENT, { detail: tab }));
    c.style.willChange = "transform";
    c.style.transition = n.style.transition = ms ? `transform ${ms}ms ${EASE_OUT}` : "none";
    c.style.transform = `translateX(${dir * w}px)`;
    n.style.transform = "translateX(0px)";
    later(() => {
      onSwipe(tab);
      later(() => {
        busy = false;
        // רשת ביטחון: אם הלשונית לא התחלפה, חוזרים למקום ולא נשארים באמצע
        if (cur !== tab) { park(tab); if (box[cur]) { box[cur].style.transition = box[cur].style.transform = box[cur].style.willChange = ""; } window.dispatchEvent(new CustomEvent(TAB_EVENT, { detail: null })); }
      }, 60);
    }, ms + 16);
    return true;
  }

  function settle() {
    const c = box[cur], t = nb, dx = lastDx; lastDx = 0;
    if (c) { c.style.transition = `transform 200ms ${EASE}`; c.style.transform = ""; }
    if (t) { const n = box[t]; n.style.transition = `transform 200ms ${EASE}`; n.style.transform = `translateX(${dx > 0 ? -innerWidth : innerWidth}px)`; }
    later(() => { if (s && s.on) return; if (c) { c.style.transition = ""; c.style.willChange = ""; } if (t && nb === t) park(t); }, 230);
  }

  const mine = (list) => { for (let i = 0; i < list.length; i++) if (list[i].identifier === s.id) return list[i]; return null; };
  const onStart = (e) => {
    if (s && (s.on || mine(e.touches))) { if (!s.on && e.touches.length > 1) s.no = true; return; }
    if (e.touches.length !== 1 || busy || !cur) { s = null; return; }
    const t = e.target;
    if (t.closest && t.closest(SKIP)) { s = null; return; }
    const p = e.touches[0];
    s = { id: p.identifier, x: p.clientX, y: p.clientY, t: performance.now(), on: false, no: false, dx: 0, pts: [], sc: sideScroller(t) };
  };
  const onMove = (e) => {
    if (!s || s.no) return;
    const p = mine(e.touches); if (!p) return;
    if (s.on && e.cancelable) e.preventDefault();
    let dx = p.clientX - s.x; const dy = p.clientY - s.y;
    if (!s.on) {
      if (Math.abs(dy) > 10 && Math.abs(dy) >= Math.abs(dx)) { s.no = true; return; }
      if (Math.abs(dx) < 10 || Math.abs(dx) < Math.abs(dy) * 1.4) return;
      if (s.sc && canScroll(s.sc, dx)) { s.no = true; return; }
      s.on = true; s.x = p.clientX - (dx > 0 ? 1 : -1);   // מכאן הדף עוקב אחרי האצבע, בלי קפיצה
      root.setAttribute("data-swiping", "1");
      dx = p.clientX - s.x;
    }
    if (e.cancelable) e.preventDefault();
    s.dx = dx;
    const now = performance.now(); s.pts.push([p.clientX, now]);
    while (s.pts.length > 2 && now - s.pts[0][1] > 120) s.pts.shift();
    follow(dx);
  };
  const onEnd = (e) => {
    if (!s) return;
    if (e.type === "touchend" && mine(e.touches)) return;
    const st = s; s = null; if (!st.on) return;
    later(() => root.removeAttribute("data-swiping"), 0);
    const a = st.pts[0], b = st.pts[st.pts.length - 1];
    const vel = a && b && b[1] > a[1] ? (b[0] - a[0]) / (b[1] - a[1]) : st.dx / Math.max(1, performance.now() - st.t);
    const far = Math.min(110, Math.max(48, innerWidth * 0.2));
    const enough = Math.abs(st.dx) > far || (Math.abs(st.dx) > 24 && Math.abs(vel) > 0.3 && (vel > 0) === (st.dx > 0));
    if (!(enough && go(st.dx > 0 ? 1 : -1, vel))) settle();
  };
  root.addEventListener("touchstart", onStart, { passive: true });
  root.addEventListener("touchmove", onMove, { passive: false });
  root.addEventListener("touchend", onEnd, { passive: true });
  root.addEventListener("touchcancel", onEnd, { passive: true });

  return {
    attach, show,
    forget: (t) => { y[t] = 0; if (box[t] && t !== cur) hide(t); },   // הפעם הבאה מתחילה מלמעלה
    destroy() {
      timers.forEach(clearTimeout);
      root.removeEventListener("touchstart", onStart); root.removeEventListener("touchmove", onMove);
      root.removeEventListener("touchend", onEnd); root.removeEventListener("touchcancel", onEnd);
    },
  };
}
