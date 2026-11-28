import { useState, useRef, useEffect, useLayoutEffect, useMemo } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, Check, Search } from "lucide-react";

// ─────────────────────────────────────────────────────────────────────────────
// בחירה מעוצבת במקום <select> של הדפדפן. ה-select הרגיל פותח בטלפון את
// התפריט המכני של המערכת (גלגלת אפורה של אנדרואיד/גוגל) שלא שייך לעיצוב
// של האתר. כאן: כפתור באותו סגנון של שדות הטופס, ורשימה מעוצבת שנפתחת
// מתחתיו (או מעליו כשאין מקום), עם חיפוש כשיש הרבה אפשרויות.
//
// options: [{ value, label }] · onChange(value) מקבל את הערך עצמו (לא event).
// ─────────────────────────────────────────────────────────────────────────────
export default function ZSelect({ value, onChange, options, placeholder = "בחר...", style, theme = "light" }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [pos, setPos] = useState(null);
  const btnRef = useRef(null);
  const listRef = useRef(null);
  const dark = theme === "dark";

  const current = options.find(o => String(o.value) === String(value));
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    return t ? options.filter(o => String(o.label).toLowerCase().includes(t)) : options;
  }, [q, options]);

  // מיקום הרשימה לפי הכפתור; נפתחת למעלה אם למטה אין מספיק מקום
  useLayoutEffect(() => {
    if (!open || !btnRef.current) return;
    const place = () => {
      const r = btnRef.current.getBoundingClientRect();
      const below = window.innerHeight - r.bottom;
      const up = below < 260 && r.top > below;
      const maxH = Math.max(160, Math.min(320, (up ? r.top : below) - 16));
      setPos({ left: r.left, width: r.width, top: up ? undefined : r.bottom + 6,
               bottom: up ? window.innerHeight - r.top + 6 : undefined, maxH });
    };
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [open]);

  useEffect(() => {
    if (!open) { setQ(""); return; }
    const onDown = e => {
      if (btnRef.current?.contains(e.target) || listRef.current?.contains(e.target)) return;
      setOpen(false);
    };
    const onKey = e => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("touchstart", onDown, { passive: true });
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("touchstart", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const pick = v => { setOpen(false); if (String(v) !== String(value)) onChange(v); };

  const panel = dark
    ? { bg: "rgba(22,26,34,0.98)", border: "rgba(255,255,255,0.12)", text: "#f2f2f7", muted: "#9aa0a8", hover: "rgba(255,255,255,0.07)", sel: "rgba(229,9,36,0.16)", accent: "#FF3348" }
    : { bg: "#ffffff", border: "#d2d2d7", text: "#1d1d1f", muted: "#86868b", hover: "#f2f2f7", sel: "#e8f1fd", accent: "#0071e3" };

  return (
    <>
      <button
        ref={btnRef} type="button" aria-haspopup="listbox" aria-expanded={open}
        onClick={() => setOpen(o => !o)}
        style={{
          ...style, display: "flex", alignItems: "center", justifyContent: "space-between",
          gap: 8, cursor: "pointer", textAlign: "right", direction: "rtl",
          color: current ? (style?.color || panel.text) : panel.muted,
        }}
      >
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", minWidth: 0 }}>
          {current ? current.label : placeholder}
        </span>
        <ChevronDown size={16} color={panel.muted}
          style={{ flexShrink: 0, transition: "transform 160ms ease", transform: open ? "rotate(180deg)" : "none" }} />
      </button>
      {open && pos && createPortal(
        <div ref={listRef} role="listbox" dir="rtl" style={{
          position: "fixed", zIndex: 5000, left: pos.left, width: pos.width, top: pos.top, bottom: pos.bottom,
          maxHeight: pos.maxH, display: "flex", flexDirection: "column", overflow: "hidden",
          background: panel.bg, border: `1px solid ${panel.border}`, borderRadius: 12,
          boxShadow: "0 12px 34px rgba(0,0,0,0.22)", fontFamily: "inherit",
          animation: "zvSelIn 140ms ease-out",
        }}>
          <style>{"@keyframes zvSelIn{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}"}</style>
          {options.length > 10 && (
            <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "8px 10px", borderBottom: `1px solid ${panel.border}` }}>
              <Search size={14} color={panel.muted} />
              <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="חיפוש…"
                style={{ flex: 1, border: "none", outline: "none", background: "transparent", color: panel.text, fontSize: 13, fontFamily: "inherit" }} />
            </div>
          )}
          <div style={{ overflowY: "auto", padding: 4 }}>
            {shown.length === 0 && <div style={{ padding: "10px 12px", color: panel.muted, fontSize: 13 }}>אין תוצאות</div>}
            {shown.map(o => {
              const on = String(o.value) === String(value);
              return (
                <div key={String(o.value)} role="option" aria-selected={on} onClick={() => pick(o.value)}
                  onMouseEnter={e => { if (!on) e.currentTarget.style.background = panel.hover; }}
                  onMouseLeave={e => { if (!on) e.currentTarget.style.background = "transparent"; }}
                  style={{
                    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8,
                    padding: "9px 11px", borderRadius: 8, cursor: "pointer", fontSize: 13,
                    color: on ? panel.accent : panel.text, fontWeight: on ? 700 : 500,
                    background: on ? panel.sel : "transparent",
                  }}>
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{o.label}</span>
                  {on && <Check size={15} color={panel.accent} style={{ flexShrink: 0 }} />}
                </div>
              );
            })}
          </div>
        </div>,
        document.body
      )}
    </>
  );
}

// עזר: רשימת מחרוזות → options
export const opts = (arr) => arr.map(v => ({ value: v, label: v }));
