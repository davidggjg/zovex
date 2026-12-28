import { createRoot } from "react-dom/client";
import { colors, btnMetal, btnGhost, rimmed } from "@/theme/tokens";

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
        position: "fixed", inset: 0, zIndex: 6000, background: "rgba(6,6,8,0.8)",
        backdropFilter: "blur(5px)", WebkitBackdropFilter: "blur(5px)",
        display: "flex", alignItems: "center", justifyContent: "center", padding: 16,
        animation: "zvCfFade 150ms ease-out", fontFamily: "inherit",
      }}>
        <style>{"@keyframes zvCfFade{from{opacity:0}to{opacity:1}}@keyframes zvCfPop{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}}"}</style>
        <div onClick={e => e.stopPropagation()} style={{
          width: "100%", maxWidth: 390, ...rimmed(colors.surface), borderRadius: 34, padding: "26px 24px 20px",
          boxShadow: "0 40px 80px -20px #000", animation: "zvCfPop 180ms cubic-bezier(.2,.8,.2,1)",
        }}>
          <div style={{ color: colors.text, fontSize: 16, lineHeight: 1.6, whiteSpace: "pre-wrap", fontWeight: 600 }}>{String(message)}</div>
          <div style={{ display: "flex", gap: 8, marginTop: 18 }}>
            <button autoFocus onClick={() => done(true)} style={{
              ...btnMetal, flex: 1, padding: "13px 0", fontSize: 15,
              ...(danger ? { background: colors.primary, color: "#fff", boxShadow: "none" } : {}),
            }}>{ok}</button>
            <button onClick={() => done(false)} style={{
              ...btnGhost, flex: 1, padding: "13px 0", fontSize: 15,
            }}>{cancel}</button>
          </div>
        </div>
      </div>
    );
  });
}
