import { colors, metal, radius } from "@/theme/tokens";

// שני כפתורים רחבים: מתורגם | מדובב. מוצג רק כשיש באמת שתי גרסאות —
// ההחלטה מתקבלת ב-dubs.js, והקורא פשוט לא מרנדר את זה בלי זוג.
export default function DubToggle({ dubbed, onChange, style }) {
  const btn = (on, label, value) => (
    <button key={label} role="radio" aria-checked={on} onClick={() => { if (!on) onChange(value); }}
      style={{ flex: 1, minHeight: 50, padding: "12px 10px", borderRadius: radius.pill, cursor: "pointer",
               fontFamily: "inherit", fontSize: 16.5, fontWeight: 800,
               background: on ? metal : "rgba(26,27,32,0.9)",
               color: on ? colors.ink : colors.textSecondary,
               border: "1px solid " + (on ? "transparent" : "rgba(255,255,255,0.09)") }}>
      {label}
    </button>
  );
  return (
    <div role="radiogroup" aria-label="שפת הצפייה" className="zv-dub" style={{ display: "flex", gap: 10, ...style }}>
      {btn(!dubbed, "מתורגם", false)}
      {btn(dubbed, "מדובב", true)}
    </div>
  );
}
