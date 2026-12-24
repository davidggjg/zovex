import { useEffect, useState } from "react";
import { Home, Search, Heart, User as UserIcon } from "lucide-react";
import { colors } from "@/theme/tokens";
import ZvIcon from "./ZvIcons";
import { TAB_EVENT } from "./swipeTabs";

// ─────────────────────────────────────────────────────────────────────────────
// הסרגל התחתון: העתק של bottomNav מהאפליקציה (HomeScreen.js).
//
// רצועה על כל רוחב התחתית, לא קפסולה צפה: ‎rgba(10,11,16,0.98)‎ עם קו אור
// דק למעלה (topLight). חמישה פריטים, מימין לשמאל: בית, חיפוש, מועדפים,
// פרופיל, תמיכה. כל פריט הוא אייקון 24 ותווית 10 מתחתיו. הפעיל מקבל
// רקע focusTint ברדיוס 16, אייקון ב-primaryHi ותווית לבנה ומודגשת.
//
// התמיכה עברה לכאן מהבועה הצפה, כמו באפליקציה: שם הבועה ישבה על פוסטרים
// ועל תגי LIVE והסתירה אותם.
//
// בטלוויזיה ובמסך מחשב רחב אין סרגל תחתון. שם יש SideMenu.
// ─────────────────────────────────────────────────────────────────────────────
export default function BottomNav({ active, onHome, onSearch, onFavorites, onUser, onSupport, user }) {
  // בהחלקת אצבע הסרגל מתעדכן ברגע שהאצבע עוזבת, לפני שהדף סיים לזוז
  const [ahead, setAhead] = useState(null);
  useEffect(() => { setAhead(null); }, [active]);
  useEffect(() => {
    const f = (e) => setAhead(e.detail);
    window.addEventListener(TAB_EVENT, f);
    return () => window.removeEventListener(TAB_EVENT, f);
  }, []);
  const shown = ahead || active;

  const item = (key, label, onClick, icon) => {
    const on = shown === key;
    return (
      <button key={key} type="button" onClick={onClick} aria-label={label}
        aria-current={on ? "page" : undefined}
        className="zv-bnav__item" data-on={on ? "1" : undefined}
        style={{
          flex: 1, display: "flex", flexDirection: "column", alignItems: "center",
          justifyContent: "center", padding: "7px 0 5px", margin: "0 2px", borderRadius: 16,
          background: "none", border: "none", cursor: "pointer",
          fontFamily: "inherit", minWidth: 0,
          transition: "background-color 180ms ease, transform 100ms ease-out",
        }}>
        {icon(on)}
        <span style={{ marginTop: 3, fontSize: 11, lineHeight: "14px",
                       fontWeight: on ? 800 : 600,
                       color: on ? colors.text : colors.textMuted }}>{label}</span>
      </button>
    );
  };
  const ic = (Icon, fill) => (on) => (
    <Icon size={24} color={on ? colors.primaryHi : colors.textMuted}
          fill={on && fill ? "rgba(255,58,60,0.22)" : "none"} strokeWidth={on ? 2.1 : 1.8} />
  );

  return (
    <nav aria-label="ניווט" style={{
      position: "fixed", left: 0, right: 0, bottom: 0, zIndex: 999,
      background: "linear-gradient(#17181C, #0C0D0F)",
      borderTop: "1px solid rgba(255,255,255,0.11)",
      borderRadius: "26px 26px 0 0", boxShadow: "0 -16px 32px -10px rgba(0,0,0,0.75)",
      paddingBottom: "env(safe-area-inset-bottom, 0px)",
    }}>
      {/* פריסה ב-RTL: הילד הראשון הוא הימני. באפליקציה הסדר בקוד הפוך
          כי המנוע שם נעול על LTR; כאן הדפדפן עושה את זה לבד. */}
      <div dir="rtl" style={{ display: "flex", alignItems: "center",
                              padding: "8px 8px 9px", maxWidth: 640, margin: "0 auto" }}>
        {item("home", "בית", onHome, ic(Home, true))}
        {item("search", "חיפוש", onSearch, ic(Search, false))}
        {item("fav", "מועדפים", onFavorites, ic(Heart, true))}
        {item("user", "פרופיל", onUser, (on) => user?.picture
          ? <img src={user.picture} alt="" style={{ width: 24, height: 24, borderRadius: 12, display: "block" }} />
          : ic(UserIcon, false)(on))}
        {item("support", "תמיכה", onSupport, (on) => <span style={{ color: on ? colors.primaryHi : colors.textMuted, display: "block" }}><ZvIcon name="support" size={24} strokeWidth={on ? 2.1 : 1.8} /></span>)}
      </div>
    </nav>
  );
}
