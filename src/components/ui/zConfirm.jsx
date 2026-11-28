import { createRoot } from "react-dom/client";

// ─────────────────────────────────────────────────────────────────────────────
// חלון אישור מעוצב במקום window.confirm של הדפדפן (התיבה האפורה המכנית).
//   if (!(await zConfirm("למחוק?"))) return;
// מחזיר Promise<boolean>. Enter = אישור, Escape / לחיצה ברקע = ביטול.
// ─────────────────────────────────────────────────────────────────────────────
export function zConfirm(message, { ok = "אישור", cancel = "ביטול", danger = /מחק|הסר|למחוק|להסיר/.test(String(message)) } = {}) {
  return new Promise(resolve => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    const done = v => {
      window.removeEventListener("keydown", onKey);
      root.unmount(); host.remove(); resolve(v);
    };
    const onKey = e => { if (e.key === "Escape") done(false); if (e.key === "Enter") done(true); };
    window.addEventListener("keydown", onKey);
    root.render(
      <div onClick={() => done(false)} role="alertdialog" aria-modal="true" dir="rtl" style={{
        position: "fixed", inset: 0, zIndex: 6000, background: "rgba(0,0,0,0.55)",
        backdropFilter: "blur(5px)", WebkitBackdropFilter: "blur(5px)",
        display: "flex", alignItems: "center", justifyContent: "center", padding: 16,
        animation: "zvCfFade 150ms ease-out", fontFamily: "inherit",
      }}>
        <style>{"@keyframes zvCfFade{from{opacity:0}to{opacity:1}}@keyframes zvCfPop{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}}"}</style>
        <div onClick={e => e.stopPropagation()} style={{
          width: "100%", maxWidth: 380, background: "#fff", borderRadius: 18, padding: "22px 20px 16px",
          boxShadow: "0 24px 60px rgba(0,0,0,0.35)", animation: "zvCfPop 180ms cubic-bezier(.2,.8,.2,1)",
        }}>
          <div style={{ color: "#1d1d1f", fontSize: 15, lineHeight: 1.6, whiteSpace: "pre-wrap", fontWeight: 600 }}>{String(message)}</div>
          <div style={{ display: "flex", gap: 8, marginTop: 18 }}>
            <button autoFocus onClick={() => done(true)} style={{
              flex: 1, border: "none", borderRadius: 12, padding: "11px 0", fontSize: 14, fontWeight: 800,
              color: "#fff", background: danger ? "#ff3b30" : "#0071e3", cursor: "pointer", fontFamily: "inherit",
            }}>{ok}</button>
            <button onClick={() => done(false)} style={{
              flex: 1, border: "1px solid #d2d2d7", borderRadius: 12, padding: "11px 0", fontSize: 14, fontWeight: 700,
              color: "#1d1d1f", background: "#f5f5f7", cursor: "pointer", fontFamily: "inherit",
            }}>{cancel}</button>
          </div>
        </div>
      </div>
    );
  });
}
