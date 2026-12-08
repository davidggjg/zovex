/* ZOVEX · גרסת אפליקציה בפאנל: מצב חי של קובץ ה-APK בשרת, כפתור "רענן APK" וקישור לשיתוף.
   היום לוחצים "שמור" ולא יודעים אם הקובץ ירד. כאן רואים: מוריד… → ✓ הקובץ בשרת · 68.5MB · 1.0.107,
   או שגיאה מפורשת. נתונים: POST /app/apk/state · /app/apk/refresh · /app/version/set. */
(function () {
  if (window.__zvApk) return; window.__zvApk = true;
  const msg = document.getElementById("verMsg"); if (!msg) return;
  const st = document.createElement("style"); st.textContent = `
  .zva{margin-top:10px;padding:12px 14px;border-radius:12px;background:rgba(0,0,0,.035);font-size:13px;line-height:1.6;color:#1d1d1f}
  .zva b{font-weight:700}
  .zva .ok{color:#1f8a3d}.zva .bad{color:#c4291f}.zva .warn{color:#b25000}
  .zva-bar{height:6px;border-radius:99px;background:rgba(0,0,0,.08);overflow:hidden;margin:6px 0 2px}
  .zva-bar i{display:block;height:100%;background:#0071e3;border-radius:99px;transition:width .4s}
  .zva-link{display:flex;gap:6px;align-items:center;margin-top:8px}
  .zva-link input{flex:1;direction:ltr;font-size:13px;margin:0!important}
  .zva-row{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
  .zva-steps{color:#6e6e73;font-size:12px;margin-top:8px}
  .zva-row a.mini{display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;background:rgba(0,113,227,.1);color:#0071e3;font-size:13px;font-weight:600}`;
  document.head.appendChild(st);

  const box = document.createElement("div"); box.id = "zvApk"; box.className = "zva"; box.textContent = "בודק את קובץ ה-APK בשרת…";
  msg.parentNode.insertBefore(box, msg.nextSibling);
  const row = document.createElement("div"); row.className = "zva-row";
  row.innerHTML = `<button class="mini sec" id="zvaRefresh">🔄 רענן APK</button><a class="mini sec" id="zvaUpload" target="_blank" style="display:none;text-decoration:none">⬆️ העלאה מהמחשב (מהיר)</a>`;
  box.parentNode.insertBefore(row, box);

  const E = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const post = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(Object.assign({ password: PASS }, b || {})) });
  const mins = s => s == null ? "" : s < 90 ? `עוד ~${s} שנ׳` : `עוד ~${Math.round(s / 60)} דק׳`;
  let timer = null, until = 0;

  function render(s) {
    const up = document.getElementById("zvaUpload");
    if (s.upload_page) { up.href = s.upload_page; up.style.display = ""; }
    let h = "";
    if (s.downloading) {
      const pct = s.total_mb ? Math.min(100, Math.round(s.got_mb / s.total_mb * 100)) : 0;
      h = `<div>⏳ <b>מוריד את הקובץ מהקישור…</b> ${s.got_mb}MB${s.total_mb ? " מתוך " + s.total_mb + "MB (" + pct + "%)" : ""} · ${s.speed_kbps}KB/ש ${mins(s.eta_s)}</div>
        <div class="zva-bar"><i style="width:${pct}%"></i></div>`;
      if (s.eta_s > 300 && s.upload_page) h += `<div class="warn">הקו מהשרת איטי. מהיר יותר: הורד את הקובץ למחשב ולחץ "העלאה מהמחשב".</div>`;
      h += `<div class="zva-steps">עד שההורדה תסתיים, האפליקציה מקבלת "נסו שוב" ולא קובץ ישן.</div>`;
    } else if (s.match) {
      h = `<div class="ok">✓ <b>הקובץ בשרת</b> · ${s.size_mb}MB · גרסה ${E(s.file_version)} · ${E(s.updated)}</div>
        <div class="zva-link"><input readonly value="${E(s.public_url)}" id="zvaUrl"><button class="mini sec" id="zvaCopy">העתק</button></div>
        <div class="zva-steps">זה הקישור לשליחה לאנשים. אפשר עכשיו להעלות את "גרסה מינימלית" ל-${E(s.file_version)} אם צריך עדכון כפוי.</div>`;
    } else {
      h = `<div class="bad">✗ <b>הקובץ בשרת אינו הגרסה האחרונה</b> — בשרת: ${E(s.file_version || "אין קובץ")} · אחרונה: ${E(s.latest || "—")}</div>`;
      if (s.error) h += `<div class="bad">${E(s.error)}</div>`;
      h += `<div class="zva-steps">בינתיים האפליקציה מקבלת "נסו שוב" ולא קובץ ישן. אל תעלה את "גרסה מינימלית" עד שיופיע ✓.
        ${s.upload_page ? 'לחץ "רענן APK" אחרי שהגרסה פורסמה, או "העלאה מהמחשב".' : 'לחץ "רענן APK" אחרי שהגרסה פורסמה.'}</div>`;
    }
    box.innerHTML = h;
    const cp = document.getElementById("zvaCopy");
    if (cp) cp.onclick = async () => {
      const i = document.getElementById("zvaUrl");
      try { await navigator.clipboard.writeText(i.value); } catch (e) { i.select(); document.execCommand("copy"); }
      cp.textContent = "הועתק ✓"; setTimeout(() => cp.textContent = "העתק", 1500);
    };
  }

  async function poll() {
    clearTimeout(timer);
    try {
      const r = await post("/app/apk/state");
      if (!(r.headers.get("content-type") || "").includes("json")) { box.textContent = "השרת עוד לא מעודכן למצב APK — צריך להריץ את ההתקנה."; return; }
      const s = await r.json();
      if (!r.ok) { box.innerHTML = `<span class="bad">${E(s.detail || "שגיאה " + r.status)}</span>`; return; }
      render(s);
      if (s.downloading || (Date.now() < until && !s.match && !s.error)) timer = setTimeout(poll, 2500);
    } catch (e) { box.textContent = "אין חיבור לשרת"; }
  }
  const watch = (sec) => { until = Date.now() + sec * 1000; setTimeout(poll, 600); };

  document.getElementById("zvaRefresh").onclick = async (ev) => {
    const b = ev.currentTarget; b.disabled = true;
    try {
      const r = await post("/app/apk/refresh", { force: true }); const d = await r.json().catch(() => ({}));
      if (!r.ok) box.innerHTML = `<span class="bad">${E(d.detail || "שגיאה " + r.status)}</span>`;
      else watch(90);
    } finally { b.disabled = false; }
  };

  // שמירה שמראה את הודעת השרת (409 = "לא מעלים מינימלית לפני שהקובץ אומת") במקום "שמירה נכשלה"
  window.saveVersion = async function () {
    msg.textContent = "שומר...";
    try {
      const r = await post("/app/version/set", { latest: $("v_latest").value, min: $("v_min").value, url: $("v_url").value, notes: $("v_notes").value });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { msg.innerHTML = `<span class="err">${E(d.detail || "שמירה נכשלה (" + r.status + ")")}</span>`; return; }
      msg.innerHTML = '<span class="ok">נשמר ✓</span>' + (d.apk_refresh_started ? " · מוריד את הקובץ לשרת…" : "");
      watch(90);
    } catch (e) { msg.innerHTML = '<span class="err">שמירה נכשלה — אין חיבור לשרת</span>'; }
  };

  const origLoad = window.loadVersion;
  if (typeof origLoad === "function") window.loadVersion = async function () { const r = await origLoad.apply(this, arguments); poll(); return r; };
  if (typeof PASS !== "undefined" && PASS) poll();
})();
