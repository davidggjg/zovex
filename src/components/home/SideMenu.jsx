import { useEffect, useRef, useState, useCallback } from "react";
import { colors, font, radius, spacing } from "@/theme/tokens";
import ZvIcon, { categoryIconName } from "./ZvIcons";

// ─────────────────────────────────────────────────────────────────────────────
// תפריט הצד: העתק של TvSidebar מהאפליקציה (zovex-android/src/components).
//
// ההתנהגות זהה:
//   · רצועה צמודה לימין המסך. רוחבה המלא 280, ובמצב סגור נראים ממנה 72
//     פיקסלים בלבד: עמודת הסמלים.
//   · אין כפתור "פתח". התפריט נפתח כשהפוקוס נכנס אליו (חץ ימינה מהתוכן
//     בשלט) ונסגר כשהוא יוצא (חץ שמאלה). במחשב גם ריחוף העכבר פותח.
//   · האנימציה היא translateX, 180ms בפתיחה ו-140ms בסגירה, עם ease-out
//     קובי. כמו באפליקציה, הרוחב לא משתנה. רק המיקום זז, וזה רץ על
//     המרכיב בלי לחשב פריסה מחדש.
//   · הסגירה מחכה 140ms: מעבר בין שני פריטים הוא blur ואחריו focus, ובלי
//     ההשהיה התפריט היה נסגר ונפתח בכל לחיצת חץ בתוכו.
//
// בכוונה זה ‎<aside>‎ ולא ‎<nav>‎: TvNavigation מחפש ‎nav‎ כדי לנתב את
// הסרגל התחתון, והתפריט הזה צריך ניווט גאומטרי רגיל.
// ─────────────────────────────────────────────────────────────────────────────
export const RAIL = 72;
export const PANEL = 280;

// לכל קטגוריה סמל משלה, מצויר ב-ZvIcons. לא אימוג'י ולא נקודה: כשהתפריט
// סגור רואים רק את עמודת הסמלים, ולכן היא לבדה צריכה לומר איפה אתה.
const glyphFor = (c) => <ZvIcon name={categoryIconName(c)} size={24} />;

// פריטי הפעולה שבטלפון יושבים בסרגל התחתון. בטלוויזיה ובמחשב אין סרגל
// תחתון, ולכן הם נכנסים לתפריט מתחת לקטגוריות, באותו מבנה פריט.
export default function SideMenu({ categories, current, catName, onPick, actions = [] }) {
  const [open, setOpen] = useState(false);
  const inside = useRef(0);
  const timer = useRef(null);
  const hover = useRef(false);

  useEffect(() => () => clearTimeout(timer.current), []);

  const sync = useCallback(() => {
    clearTimeout(timer.current);
    if (inside.current > 0 || hover.current) { setOpen(true); return; }
    timer.current = setTimeout(() => setOpen(false), 140);
  }, []);

  const onFocus = () => { inside.current = 1; sync(); };
  const onBlur = (e) => {
    // focusout מגיע גם במעבר בין שני פריטים בתוך התפריט. ‎relatedTarget‎
    // אומר לאן הפוקוס הולך, ואם זה עדיין בפנים זה לא יציאה.
    if (e.currentTarget.contains(e.relatedTarget)) return;
    inside.current = 0; sync();
  };

  // Escape או Back בשלט מתוך התפריט מחזירים לתוכן.
  const onKeyDown = (e) => {
    if (e.key === "Escape" || e.key === "GoBack" || e.key === "BrowserBack") {
      e.preventDefault();
      document.activeElement?.blur?.();
      inside.current = 0; sync();
    }
  };

  const list = Array.isArray(categories) ? categories : [];

  const Item = ({ k, label, glyph, active, onClick }) => (
    <button
      type="button"
      className={"zv-side__item" + (active ? " is-active" : "")}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      title={label}
      data-side-item={k}
    >
      <span className="zv-side__mark" />
      <span className="zv-side__label">{label}</span>
      <span className="zv-side__glyph">{glyph}</span>
    </button>
  );

  return (
    <aside
      className={"zv-side" + (open ? " is-open" : "")}
      aria-label="קטגוריות"
      onFocus={onFocus}
      onBlur={onBlur}
      onKeyDown={onKeyDown}
      onMouseEnter={() => { hover.current = true; sync(); }}
      onMouseLeave={() => { hover.current = false; sync(); }}
    >
      <div className="zv-side__far" />
      <div className="zv-side__near" />
      <div className="zv-side__edge" />

      <div className="zv-side__title">קטגוריות</div>

      <div className="zv-side__scroll">
        {list.map((c) => (
          <Item key={c} k={c} label={catName ? catName(c) : c} glyph={glyphFor(c)}
                active={c === current} onClick={() => onPick(c)} />
        ))}
        {actions.length > 0 && <div className="zv-side__sep" />}
        {actions.map((a) => (
          <Item key={a.key} k={a.key} label={a.label} glyph={a.glyph}
                active={!!a.active} onClick={a.onClick} />
        ))}
      </div>

      <div className="zv-side__hint">◀ חזרה לתוכן</div>
    </aside>
  );
}

// ה-CSS יושב כאן ולא inline: ‎:focus‎ ו-‎:hover‎ אינם אפשריים ב-style.
// המספרים הם של האפליקציה אחד לאחד (TvSidebar.js → StyleSheet).
export const SIDE_MENU_CSS = `
.zv-side{position:fixed;top:0;bottom:0;right:0;width:${PANEL}px;z-index:1200;
  padding-top:${spacing.xl}px;padding-bottom:${spacing.md}px;display:flex;flex-direction:column;
  direction:rtl;transform:translateX(${PANEL - RAIL}px);
  transition:transform 140ms cubic-bezier(0.33,1,0.68,1);will-change:transform}
.zv-side.is-open{transform:translateX(0);transition-duration:180ms}
.zv-side__far{position:absolute;inset:0;background:${colors.bg};opacity:.86}
.zv-side__near{position:absolute;top:0;bottom:0;right:0;width:${RAIL + 24}px;background:${colors.surface};opacity:.96}
.zv-side__edge{position:absolute;top:0;bottom:0;left:0;width:1px;background:${colors.glassBorder}}
.zv-side.is-open .zv-side__far{box-shadow:-24px 0 60px -10px rgba(0,0,0,.7)}
.zv-side__title{position:relative;color:${colors.textMuted};font-size:${font.caption}px;font-weight:800;
  text-align:right;padding:0 ${spacing.lg}px ${spacing.sm}px;white-space:nowrap}
.zv-side__scroll{position:relative;flex:1;overflow-y:auto;scrollbar-width:none;padding-bottom:${spacing.xl}px}
.zv-side__scroll::-webkit-scrollbar{display:none}
.zv-side__item{all:unset;box-sizing:border-box;display:flex;flex-direction:row;align-items:center;
  width:100%;height:52px;padding-right:${spacing.sm}px;padding-left:${spacing.lg}px;margin-bottom:2px;
  border-top-left-radius:${radius.pill}px;border-bottom-left-radius:${radius.pill}px;cursor:pointer;
  transition:background-color 120ms ease}
.zv-side__item.is-active{background:${colors.focusTint}}
.zv-side__item:hover,.zv-side__item:focus,.zv-side__item:focus-visible{background:${colors.glassActive};outline:none!important;transform:none!important}
.zv-side__mark{width:3px;height:22px;border-radius:2px;background:transparent;margin-left:${spacing.sm}px;flex-shrink:0}
.zv-side__item.is-active .zv-side__mark{background:${colors.primaryHi}}
.zv-side__label{flex:1;text-align:right;color:${colors.textSecondary};font-size:${font.body}px;font-weight:600;
  padding-right:${spacing.sm}px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.zv-side__item.is-active .zv-side__label{color:${colors.text};font-weight:800}
.zv-side__item:focus .zv-side__label{color:${colors.text}}
.zv-side__glyph{width:40px;height:40px;display:flex;align-items:center;justify-content:center;flex-shrink:0;
  color:${colors.textMuted};border-radius:12px;transition:color 120ms ease,background-color 120ms ease,filter 120ms ease}
.zv-side__item:hover .zv-side__glyph,.zv-side__item:focus .zv-side__glyph{color:${colors.text}}
.zv-side__item.is-active .zv-side__glyph{color:${colors.primaryHi};background:rgba(229,9,36,0.14);
  filter:drop-shadow(0 0 6px rgba(255,51,72,0.55))}
.zv-side__sep{height:1px;margin:10px ${spacing.lg}px 10px 0;background:${colors.glassBorder}}
.zv-side__hint{position:relative;color:${colors.textMuted};font-size:${font.caption}px;text-align:right;
  padding-right:${spacing.lg}px;opacity:0;transition:opacity 140ms ease;white-space:nowrap}
.zv-side.is-open .zv-side__hint{opacity:1}
.zv-side__label,.zv-side__title{transition:opacity 140ms ease}
.zv-side:not(.is-open) .zv-side__label,.zv-side:not(.is-open) .zv-side__title{opacity:0}
html[data-tv] .zv-side__item{height:62px}
html[data-tv] .zv-side__label{font-size:18px}
html[data-tv] .zv-side__glyph{width:46px;height:46px}
html[data-tv] .zv-side__glyph svg{width:28px;height:28px}
html[data-tv] .zv-side__title,html[data-tv] .zv-side__hint{font-size:15px}
@media (prefers-reduced-motion: reduce){.zv-side,.zv-side.is-open{transition-duration:1ms}}
`;
