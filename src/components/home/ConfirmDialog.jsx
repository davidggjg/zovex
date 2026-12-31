import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { colors, btnMetal, btnGhost, rimmed } from "@/theme/tokens";

// שאלת אישור לפני פעולה שאי אפשר לבטל. בלי ‎onOk‎ זו הודעה עם כפתור אחד.
// בזמן שהיא פתוחה שאר הדף ‎inert‎, כדי שמקלדת ושלט לא יפעילו משהו מאחוריה.
export default function ConfirmDialog({ title, text, ok, onOk, onClose }) {
  const first = useRef(null);
  useEffect(() => {
    const root = document.getElementById("root");
    const back = document.activeElement;
    if (root) root.inert = true;
    first.current && first.current.focus({ preventScroll: true });
    const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } };
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      if (root) root.inert = false;
      back && back.isConnected && back.focus && back.focus({ preventScroll: true });
    };
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  return createPortal(
    <div onClick={onClose} style={{ position: "fixed", inset: 0, zIndex: 100000, background: "rgba(6,6,8,0.82)", backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)",
         display: "flex", alignItems: "center", justifyContent: "center", padding: 20, direction: "rtl" }}>
      <div role="alertdialog" aria-modal="true" aria-label={title} onClick={e => e.stopPropagation()}
        className="zv-pop" style={{ ...rimmed(colors.surface), width: "100%", maxWidth: 380, borderRadius: 34,
                 padding: "26px 24px 22px", textAlign: "center", boxShadow: "0 40px 80px -20px #000" }}>
        <div style={{ fontSize: 19, fontWeight: 800, color: colors.text }}>{title}</div>
        <div style={{ fontSize: 14.5, lineHeight: 1.6, color: colors.textSecondary, margin: "10px 0 20px",
                      overflowWrap: "anywhere" }}>{text}</div>
        <div style={{ display: "flex", gap: 10 }}>
          {/* הפוקוס נוחת על "ביטול", כדי ש-Enter בטעות לא ימחק */}
          <button ref={first} type="button" onClick={onClose}
            style={{ ...btnGhost, flex: 1, padding: "13px 10px", fontSize: 15 }}>{onOk ? "ביטול" : "הבנתי"}</button>
          {onOk && (
            <button type="button" onClick={() => { onClose(); onOk(); }}
              style={{ ...btnMetal, flex: 1, padding: "13px 10px", fontSize: 15, background: colors.primary, color: "#fff" }}>{ok}</button>
          )}
        </div>
      </div>
    </div>, document.body);
}
