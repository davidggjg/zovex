/* ZOVEX · טאב "ביקורות" בפאנל הראשי. ניהול הביקורות מהאפליקציה יושב רק כאן.
   נתונים: POST /admin/reviews/list · POST /admin/reviews/delete  (סיסמת הפאנל, כמו כל הפאנל). */
(function () {
  if (window.__zvRev) return; window.__zvRev = true;
  const ask = m => window.zvConfirm ? window.zvConfirm(m) : Promise.resolve(confirm(m));
  const E = s => (typeof esc === "function" ? esc(s) : String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])));
  const st = document.createElement("style"); st.textContent = `
  .zvr-sum{display:flex;flex-wrap:wrap;gap:18px;align-items:center;margin:4px 0 14px}
  .zvr-avg{font-size:40px;font-weight:800;line-height:1;color:#1d1d1f}
  .zvr-avg small{display:block;font-size:13px;font-weight:600;color:#6e6e73;margin-top:6px}
  .zvr-hist{flex:1;min-width:200px;display:grid;gap:4px}
  .zvr-hr{display:grid;grid-template-columns:38px 1fr 40px;gap:8px;align-items:center;font-size:12px;color:#6e6e73;cursor:pointer}
  .zvr-hr .bar{height:8px;border-radius:99px;background:rgba(0,0,0,.07);overflow:hidden}
  .zvr-hr .bar i{display:block;height:100%;background:#ff9f0a;border-radius:99px}
  .zvr-hr.on{color:#1d1d1f;font-weight:700}
  .zvr-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
  .zvr-bar input{flex:1;min-width:180px}
  .zvr-item{display:flex;gap:12px;align-items:flex-start;padding:12px 4px;border-top:1px solid rgba(60,60,67,.12)}
  .zvr-item img,.zvr-ph{width:40px;height:40px;border-radius:50%;flex:none;object-fit:cover;background:#e5e5ea;display:flex;align-items:center;justify-content:center;font-weight:700;color:#6e6e73}
  .zvr-b{flex:1;min-width:0}
  .zvr-h{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:baseline}
  .zvr-n{font-weight:700;color:#1d1d1f}
  .zvr-e{font-size:12px;color:#6e6e73;direction:ltr}
  .zvr-s{color:#ff9f0a;letter-spacing:1px;font-size:14px}
  .zvr-d{font-size:12px;color:#8e8e93;margin-inline-start:auto}
  .zvr-t{margin-top:4px;white-space:pre-wrap;word-break:break-word;color:#1d1d1f;font-size:14px}
  .zvr-t.empty{color:#8e8e93;font-style:italic}
  .zvr-del{flex:none}`;
  document.head.appendChild(st);

  const tabs = document.querySelector(".tabs"); if (!tabs) return;
  const tb = document.createElement("button"); tb.id = "tab-reviews"; tb.textContent = "⭐ ביקורות"; tabs.appendChild(tb);
  const pane = document.createElement("div"); pane.id = "pane-reviews"; pane.className = "hidden";
  pane.innerHTML = `<div class="card"><div class="toprow"><h2>ביקורות מהאפליקציה <span id="zvrCount" class="pill"></span></h2>
      <button class="mini sec" id="zvrReload">↻ רענן</button></div>
    <div class="muted">כל משתמש יכול לכתוב ביקורת אחת (עריכה מחליפה אותה). האימייל מוצג רק כאן ולא לציבור.</div>
    <div id="zvrSum" class="zvr-sum"></div>
    <div class="zvr-bar"><input id="zvrQ" placeholder="חיפוש בשם, אימייל או טקסט…"></div>
    <div id="zvrList"><div class="muted">טוען…</div></div></div>`;
  const anyPane = document.querySelector('[id^="pane-"]'); anyPane.parentElement.appendChild(pane);

  let data = null, star = 0, busy = false;
  const stars = n => "★".repeat(n) + "☆".repeat(5 - n);
  const when = ts => { try { return new Date(ts).toLocaleString("he-IL", { dateStyle: "short", timeStyle: "short" }); } catch (e) { return ""; } };

  async function load() {
    if (busy) return; busy = true;
    $("zvrList").innerHTML = '<div class="muted">טוען…</div>';
    try {
      const r = await fetch("/admin/reviews/list", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: PASS, limit: 2000 }) });
      const ct = r.headers.get("content-type") || "";
      if (!ct.includes("json")) throw new Error("השרת עוד לא מכיר את מערכת הביקורות — צריך להריץ את ההתקנה");
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || ("שגיאה " + r.status));
      data = d; render();
    } catch (e) {
      data = null; $("zvrSum").innerHTML = ""; $("zvrCount").textContent = "";
      $("zvrList").innerHTML = `<div class="muted">${E(e.message || "שגיאת רשת")}</div>`;
    } finally { busy = false; }
  }

  async function del(id) {
    const it = (data && data.items || []).find(x => x.id === id); if (!it) return;
    if (!(await ask(`למחוק את הביקורת של ${it.name || it.email || "המשתמש"}? (${stars(it.rating)})\nהמשתמש יוכל לכתוב ביקורת חדשה.`))) return;
    try {
      const r = await fetch("/admin/reviews/delete", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password: PASS, id }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok && r.status !== 404) throw new Error(d.detail || ("שגיאה " + r.status));
    } catch (e) { alert("המחיקה נכשלה: " + (e.message || "")); return; }
    load();
  }

  function render() {
    if (!data) return;
    const h = data.histogram || {}, max = Math.max(1, ...Object.values(h).map(Number));
    $("zvrCount").textContent = data.count || 0;
    $("zvrSum").innerHTML = `<div class="zvr-avg">${data.count ? Number(data.avg).toFixed(1) : "—"}<small>${data.count ? stars(Math.round(data.avg)) + " · " + data.count + " ביקורות" : "אין עדיין ביקורות"}</small></div>
      <div class="zvr-hist">${[5, 4, 3, 2, 1].map(k => `<div class="zvr-hr${star === k ? " on" : ""}" data-k="${k}" title="סנן לפי ${k} כוכבים">
        <span>${k} ★</span><span class="bar"><i style="width:${(Number(h[k] || 0) / max) * 100}%"></i></span><span>${h[k] || 0}</span></div>`).join("")}</div>`;
    $("zvrSum").querySelectorAll("[data-k]").forEach(el => el.onclick = () => { star = star === +el.dataset.k ? 0 : +el.dataset.k; render(); });
    const q = ($("zvrQ").value || "").trim().toLowerCase();
    let items = data.items || [];
    if (star) items = items.filter(x => x.rating === star);
    if (q) items = items.filter(x => [x.name, x.email, x.text].some(v => (v || "").toLowerCase().includes(q)));
    $("zvrList").innerHTML = items.map(x => `<div class="zvr-item">
        ${x.picture ? `<img src="${E(x.picture)}" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'">`
          : `<div class="zvr-ph">${E((x.name || x.email || "?").trim().charAt(0))}</div>`}
        <div class="zvr-b"><div class="zvr-h"><span class="zvr-n">${E(x.name || "ללא שם")}</span><span class="zvr-e">${E(x.email || "")}</span>
          <span class="zvr-s" title="${x.rating} מתוך 5">${stars(x.rating)}</span>
          <span class="zvr-d">${when(x.ts)}${x.edited_ts ? " · נערך " + when(x.edited_ts) : ""}</span></div>
          <div class="zvr-t${x.text ? "" : " empty"}">${x.text ? E(x.text) : "(דירוג בלי טקסט)"}</div></div>
        <button class="mini sec zvr-del" data-del="${E(x.id)}" title="מחק ביקורת">🗑️</button></div>`).join("")
      || `<div class="muted">${data.count ? "אין ביקורות שמתאימות לסינון." : "אין עדיין ביקורות."}</div>`;
    $("zvrList").querySelectorAll("[data-del]").forEach(b => b.onclick = () => del(b.dataset.del));
  }

  $("zvrQ").addEventListener("input", render);
  $("zvrReload").onclick = load;
  const origShow = window.showTab;
  window.showTab = function (n) {
    pane.classList.add("hidden"); tb.classList.remove("active");
    if (n !== "reviews") return origShow.apply(this, arguments);
    document.querySelectorAll('[id^="pane-"]').forEach(p => p.classList.add("hidden"));
    document.querySelectorAll(".tabs button").forEach(b => b.classList.remove("active"));
    pane.classList.remove("hidden"); tb.classList.add("active"); load();
  };
  tb.onclick = () => showTab("reviews");
})();
