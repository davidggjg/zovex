import { colors, radius, depth, lift, glass } from "@/theme/tokens";
import BottomNav from "./BottomNav";
import { useState, useRef, useEffect, useCallback } from "react";
import { t, getLanguage, setLanguage, catName } from '../../i18n';

// סגנון אחיד לפריטי תפריט הפרופיל — נוסף כשהתפריט גדל מפריט אחד לארבעה.
// קישור בתוך משפט: כפתור מבחינת הנגישות, קישור מבחינת המראה.
const freeLinkStyle = {
  background: "none", border: "none", padding: 0, font: "inherit",
  color: "#fff", textDecoration: "underline", cursor: "pointer",
};

const menuItemStyle = {
  padding: "11px 14px", fontSize: 13, color: "#e5e5e5",
  cursor: "pointer", fontWeight: 600,
};
import { Search, Send, Eye, ChevronDown, X, Download } from "lucide-react";
import { SPIN, ls, lsSet } from "./helpers";
import { NetflixRows, RecentlyAddedBanner } from "./ContentRows";
import AmbientGlow, { AMBIENT_KEYFRAMES } from "./AmbientGlow";
import SupportModal from "./SupportModal";

// מסך הבית — לוגו, חיפוש, תפריט משתמש, קטגוריות, ורשימות התוכן
// סמל לכל קטגוריה. רשימה קצרה ומפורשת, עם נפילה חזרה ל-🎞️ —
// קטגוריה חדשה לא תישבר, היא רק תקבל את ברירת המחדל.
const CAT_ICON = {
  "הכל": "✨",
  "סדרות": "📺",
  "סדרות ישראליות": "🇮🇱",
  "סדרות לילדים": "🧸",
  "סדרות טורקיות": "🌙",
  "אנימה": "🌸",
  "סרטים": "🎬",
  "סרטים ישראלים": "🇮🇱",
  "סרטים לילדים (מתאים גם למשפחה)": "🧒",
  "אימה": "👻",
  "מארוול": "🦸",
  "שידורים חיים": "🔴",
  "היסטוריה": "🕘",
  "מועדפים": "❤️",
};

export default function HomePage({
  user, onLogout, loginWithGoogle, searchTerm, setSearchTerm, selectedCategory, setSelectedCategory,
  allCategories, refreshHistory, onLogoClick, onOpenSearch,
  movies, seriesMap, liveChannels, isDesktop, handleItemClick, handleContinueWatchingClick, history,
  favIds,
}) {
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  // פס ההודעה שלמעלה. נסגר לחודש ולא לתמיד: מי ששילם למישהו על ZOVEX
  // הוא כמעט תמיד משתמש חדש, ולכן הוא **יראה** אותו; ומי שכבר קרא
  // וסגר לא מקבל את אותו פס בכל כניסה. לתמיד היה אומר שמשתמש שסגר
  // אותו לפני שנה לא יידע לעולם.
  const [freeBar, setFreeBar] = useState(() => {
    try {
      const until = Number(localStorage.getItem("zovex_free_bar_until") || 0);
      return !(until && Date.now() < until);
    } catch {
      return true;   // אחסון חסום (גלישה פרטית) — מראים, לא מסתירים
    }
  });
  const closeFreeBar = useCallback(() => {
    setFreeBar(false);
    try {
      localStorage.setItem("zovex_free_bar_until",
                           String(Date.now() + 30 * 864e5));
    } catch { /* לא נורא — הפס פשוט יופיע שוב */ }
  }, []);
  const [showCatModal, setShowCatModal] = useState(false);
  const [supportOpen, setSupportOpen] = useState(false);
  // הכותרת מתכווצת אחרי גלילה קטנה. 24px ולא 0 כדי שרעידה של פיקסל
  // אחד במגע לא תגרום להבהוב בין שני המצבים.
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  const userMenuRef = useRef(null);

  // סגירת התפריט בלחיצה מחוץ לו
  useEffect(() => {
    if (!userMenuOpen) return;
    const onClickOutside = (e) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target)) setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, [userMenuOpen]);

  return (
    <div style={{ minHeight: "100vh", direction: "rtl", fontFamily: "Arial, sans-serif", position: "relative", isolation: "isolate" }}>
      <style>{SPIN}{AMBIENT_KEYFRAMES}</style>
      {/* הזוהר יושב מאחורי הכל ומשתנה לפי הקטגוריה הנבחרת */}
      <AmbientGlow seed={selectedCategory} />
      {/* פס עליון: ZOVEX חינמי, ומי שגבה כסף אינו אנחנו.
          למעלה ולא רק בכותרת התחתונה, כי הכותרת התחתונה יושבת מתחת
          לכל הקטלוג ורוב המבקרים לא מגיעים אליה אף פעם. מי ששילם
          למישהו על ZOVEX לא יחשוד בכך מעצמו — צריך שזה ייאמר לו. */}
      {freeBar && (
        <div style={{
          display: "flex", alignItems: "center", gap: 10,
          // היה שטיפה אדומה על כל רוחב המסך — הדבר הראשון שהעין
          // תופסת, לפני התוכן. אותה הודעה, בזכוכית של מערכת העיצוב.
          padding: "8px 14px", fontSize: 12.5, lineHeight: 1.45,
          color: colors.textSecondary, ...glass(20), border: "none",
          borderBottom: "1px solid rgba(255,255,255,0.12)",
          // AmbientGlow הוא position:fixed עם zIndex:0, וזה מספיק כדי
          // לצייר אותו **מעל** תוכן רגיל. בלי המיקום כאן הפס היה בקוד,
          // נמדד כ"גלוי", ולא נראה על המסך — נתפס רק בצילום מסך.
          position: "relative", zIndex: 41,
        }}>
          <span style={{ flex: 1 }}>
            {getLanguage() === "he" ? (
              <>
                <strong style={{ color: colors.text }}>ZOVEX חינמי לגמרי</strong>
                {" — אין מנוי ואין תשלום. מישהו גבה ממך כסף עליו? זה לא אנחנו, "}
                <button onClick={() => setSupportOpen(true)} style={freeLinkStyle}>
                  כתוב לנו
                </button>
                {"."}
              </>
            ) : (
              <>
                <strong style={{ color: "#fff" }}>ZOVEX is completely free</strong>
                {" — no subscription, no payment. Someone charged you for it? That was not us, "}
                <button onClick={() => setSupportOpen(true)} style={freeLinkStyle}>
                  tell us
                </button>
                {"."}
              </>
            )}
          </span>
          <button onClick={closeFreeBar}
            aria-label={getLanguage() === "he" ? "סגור" : "Close"}
            style={{ background: "none", border: "none", color: "#ffb3b8",
                     fontSize: 18, lineHeight: 1, cursor: "pointer",
                     padding: "0 4px", flexShrink: 0 }}>×</button>
        </div>
      )}

      {/* כותרת "זכוכית".
          מה שהיה: כל הגוש היה דביק — הלוגו, הפרופיל, כרטיס ההורדה
          ובורר הקטגוריות — כלומר בגלילה נשאר על המסך פס בגובה של
          כמעט שליש מסך, שאינו קשור למה שקוראים.
          מה שיש: רק השורה העליונה דביקה, והיא מתכווצת בגלילה —
          הלוגו קטן, הריפוד מתהדק. כרטיס ההורדה והקטגוריות יצאו
          מהכותרת וגוללים החוצה כמו כל תוכן אחר. */}
      <header style={{
        padding: scrolled ? "7px 14px 7px" : "14px 14px 10px",
        position: "sticky", top: 0, zIndex: 40,
        ...glass(30),
        border: "none",
        borderBottom: `1px solid ${scrolled ? "rgba(255,255,255,0.14)" : "transparent"}`,
        boxShadow: scrolled
          ? "inset 0 1px 0 rgba(255,255,255,0.14), 0 10px 30px -16px rgba(0,0,0,0.8)"
          : "inset 0 1px 0 rgba(255,255,255,0.10)",
        transition: "padding 220ms cubic-bezier(0.22,1,0.36,1), border-color 220ms ease, box-shadow 220ms ease",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <h1
            onClick={onLogoClick}
            style={{ color: colors.primary, fontSize: scrolled ? 19 : 26, fontWeight: 900,
                     letterSpacing: scrolled ? 2.5 : 4, margin: 0, flexShrink: 0, cursor: "pointer",
                     transition: "font-size 220ms cubic-bezier(0.22,1,0.36,1), letter-spacing 220ms ease" }}>ZOVEX</h1>
          {/* החיפוש ירד לסרגל התחתון (BottomNav), כמו באפליקציה: בטלפון
              האגודל מגיע לתחתית המסך, ולא לראש הדף. כשיש חיפוש פעיל
              מוצג כאן שבב שמזכיר מה מסונן ומאפשר לנקות. */}
          {searchTerm ? (
            <button onClick={() => setSearchTerm("")}
              style={{ flex: 1, display: "flex", alignItems: "center", gap: 7, minWidth: 0,
                       ...glass(20),
                       padding: "8px 13px", borderRadius: radius.pill, cursor: "pointer",
                       fontFamily: "inherit", color: colors.textSecondary, fontSize: 13 }}>
              <Search size={14} color={colors.textMuted} />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {searchTerm}
              </span>
              <span style={{ marginInlineStart: "auto", color: colors.textMuted }}>×</span>
            </button>
          ) : <div style={{ flex: 1 }} />}
          {/* אזור משתמש */}
          <div ref={userMenuRef} style={{ position: "relative", flexShrink: 0 }}>
            {user ? (
              <img
                src={user.picture} alt={user.name}
                style={{ width: 34, height: 34, borderRadius: "50%", border: "2px solid #e50914", cursor: "pointer", display: "block" }}
                onClick={() => setUserMenuOpen(o => !o)}
                title={user.name}
                onError={e => e.target.style.display = "none"}
              />
            ) : (
              <div
                onClick={() => setUserMenuOpen(o => !o)}
                title="אורח"
                style={{
                  width: 34, height: 34, borderRadius: "50%",
                  background: "#1a1a1a", border: "2px solid #333",
                  display: "flex", alignItems: "center", justifyContent: "center",
                  fontSize: 11, fontWeight: 700, color: "#ccc", cursor: "pointer"
                }}
              >
                אורח
              </div>
            )}

            {userMenuOpen && (
              <div style={{
                position: "absolute", top: 42, left: 0, background: "#1a1a1a",
                borderRadius: 12, boxShadow: "0 6px 24px rgba(0,0,0,.5)",
                border: "1px solid #333", minWidth: 170, overflow: "hidden", zIndex: 50
              }}>
                {!user && (
                  <div
                    onClick={() => { setUserMenuOpen(false); loginWithGoogle(); }}
                    style={{ ...menuItemStyle, fontWeight: 800 }}
                    onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                    onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                  >
                    🔑 {getLanguage() === "he" ? "התחבר עם Google" : "Sign in with Google"}
                  </div>
                )}
                {user && (
                  <>
                    <div style={{ padding: "10px 14px", borderBottom: "1px solid #2a2a2a" }}>
                      <div style={{ fontSize: 13, fontWeight: 700, color: "#fff", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{user.name}</div>
                      <div style={{ fontSize: 11, color: "#888", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{user.email}</div>
                    </div>
                    <div
                      onClick={() => { setSelectedCategory("היסטוריה"); setUserMenuOpen(false); refreshHistory(); }}
                      style={menuItemStyle}
                      onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                      onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                    >
                      📋 {getLanguage() === "he" ? "היסטוריית צפייה" : "Watch history"}
                    </div>
                    <div
                      onClick={() => { setSelectedCategory("מועדפים"); setUserMenuOpen(false); }}
                      style={menuItemStyle}
                      onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                      onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                    >
                      ❤️ {t("common.favorites")}
                    </div>
                  </>
                )}
                {/* הגדרות בתוך תפריט הפרופיל — שם מחפשים אותן. */}
                <div
                  onClick={() => setLanguage(getLanguage() === "he" ? "en" : "he")}
                  style={{ ...menuItemStyle, borderTop: "1px solid #2a2a2a" }}
                  onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                  onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                >
                  ⚙️ {t("common.language")}: {getLanguage() === "he" ? "עברית → English" : "English → עברית"}
                </div>
                {/* אותה הודעה שבכותרת התחתונה, גם כאן — כי הכותרת
                    התחתונה יושבת מתחת לכל הקטלוג, ומי שגולל בין אלפי
                    כרטיסים לא בהכרח מגיע אליה אי פעם. תפריט הפרופיל הוא
                    המקום שאליו הולכים כששואלים "מי עומד מאחורי זה",
                    וזו בדיוק השאלה של מי ששילם. מקביל ל"הגדרות → אודות"
                    באפליקציה. */}
                <div
                  onClick={() => { setUserMenuOpen(false); setSupportOpen(true); }}
                  style={{ ...menuItemStyle, borderTop: "1px solid #2a2a2a",
                           lineHeight: 1.5 }}
                  onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                  onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                >
                  {getLanguage() === "he" ? (
                    <>🎁 <strong>חינמי לגמרי</strong>
                      <div style={{ fontSize: 11, color: "#888", marginTop: 2 }}>
                        מישהו גבה ממך כסף? כתוב לנו
                      </div>
                    </>
                  ) : (
                    <>🎁 <strong>Completely free</strong>
                      <div style={{ fontSize: 11, color: "#888", marginTop: 2 }}>
                        Someone charged you? Tell us
                      </div>
                    </>
                  )}
                </div>
                <a
                  href={`${import.meta.env.BASE_URL}privacy/`}
                  style={{ ...menuItemStyle, display: "block", textDecoration: "none", borderTop: "1px solid #2a2a2a" }}
                  onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                  onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                >
                  🔒 {getLanguage() === "he" ? "מדיניות פרטיות" : "Privacy policy"}
                </a>
                <a
                  href={`${import.meta.env.BASE_URL}legal/`}
                  style={{ ...menuItemStyle, display: "block", textDecoration: "none" }}
                  onMouseEnter={e => e.currentTarget.style.background = "#262626"}
                  onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                >
                  📄 {getLanguage() === "he" ? "מידע ותנאים" : "Info & terms"}
                </a>
                <div
                  onClick={() => { setUserMenuOpen(false); onLogout(); }}
                  style={{ padding: "11px 14px", fontSize: 13, color: "#e50914", cursor: "pointer", fontWeight: 700, borderTop: user ? "1px solid #2a2a2a" : "none" }}
                  onMouseEnter={e => e.currentTarget.style.background = "rgba(229,9,20,0.12)"}
                  onMouseLeave={e => e.currentTarget.style.background = "transparent"}
                >
                  {user ? "🚪 יציאה מהחשבון" : "🚪 יציאה ממצב אורח"}
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* מחוץ לכותרת: אלה גוללים החוצה ואינם תופסים מקום קבוע במסך. */}
      <div style={{ padding: "11px 14px 0" }}>
        {/* כפתור אחד, ובכוונה. זו **אותה אפליקציה** לטלפון ולטלוויזיה — ה-APK
            מזהה לבד על מה הוא רץ (Platform.isTV, ו-isTelevision() בצד
            הנייטיב) ומחליף מסכים ופקדים בהתאם. שני כפתורים היו מטעים:
            ה-release בשם Tv הוא ערוץ **בדיקות**, לא "גרסה לטלוויזיה".

            התג latest מפורש בכתובת, ולא /releases/latest/ — גיטהאב מחשב
            "latest" לפי תאריך הפרסום ולא לפי שם התג, ולכן כל שחרור חדש
            חוטף את הקישור. זה בדיוק מה שקרה בעבר: שחרור בדיקה בשם Tv הפך
            לחדש יותר וכפתור ההורדה החזיר 404. */}
        <a
          href={`${import.meta.env.BASE_URL}app/`}
          style={{
            // היה כרטיס אדום גדול שתפס את כל האזור שמעל הקיפול, לפני
            // שהמשתמש ראה תוכן אחד. אותו מידע, שורה אחת, בזכוכית.
            display: "flex", alignItems: "center", gap: 10,
            padding: "9px 12px", marginBottom: 10, borderRadius: radius.card,
            ...glass(22), ...lift,
            boxShadow: `${glass(22).boxShadow}, ${depth(1).boxShadow}`,
            textDecoration: "none",
          }}
        >
          <span style={{
            width: 28, height: 28, borderRadius: radius.sm, flexShrink: 0,
            background: colors.focusTint,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}>
            <Download size={15} color={colors.primaryHi} />
          </span>
          <span style={{ display: "flex", flexDirection: "column", gap: 2, minWidth: 0 }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: colors.text }}>
              {t("home.downloadApp")}
            </span>
            <span style={{ fontSize: 11, color: colors.textMuted }}>
              {t("home.downloadAppSub")}
            </span>
          </span>
        </a>
        <div style={{ paddingBottom: 11 }}>
          <button
            onClick={() => setShowCatModal(true)}
            style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, width: "100%", ...glass(22), borderRadius: radius.card, padding: "11px 14px", cursor: "pointer", fontFamily: "inherit" }}
          >
            <span style={{ fontSize: 14, fontWeight: 800, color: "#fff", display: "flex", alignItems: "center", gap: 6 }}>
              {selectedCategory === "שידורים חיים" && <Eye size={14} color="#e50914" />}
              קטגוריות: {selectedCategory}
            </span>
            <ChevronDown size={20} color="#e50914" />
          </button>
        </div>
      </div>

      {/* תפריט קטגוריות במסך מלא — נפתח מהכפתור למעלה */}
      {showCatModal && (
        /* ── בורר הקטגוריות ───────────────────────────────────────────
           מה שהיה: רשימת טקסט ממורכז על שחור 92%, וכפתור X לבן
           ‎position: fixed‎ בתחתית המסך שריחף מעל הרשימה וכיסה את
           הפריט האחרון — "היסטוריה". הפריט פשוט לא היה לחיץ.

           מה שיש: גיליון זכוכית, סגירה בפינה (לעולם לא מעל התוכן),
           ושורות גלולה עם סמל. הנבחרת נושאת מדרג ורוד→סגול→תכלת —
           זה הצבע החזק היחיד כאן, והוא על **פריט אחד בלבד**. זה מה
           שמאפשר לו להיות עז בלי שהמסך ייראה כבד. */
        <div
          onClick={() => setShowCatModal(false)}
          style={{ // 1100 ולא 300: סרגל הניווט הצף יושב על 999, והוא
                   // כיסה את שתי השורות האחרונות בגיליון. זו בדיוק
                   // אותה תקלה של כפתור ה-X, בלבוש אחר — ולכן הבדיקה
                   // עוברת על **כל** הפריטים ולא על אחד.
                   position: "fixed", inset: 0, zIndex: 1100,
                   background: "rgba(6,9,14,0.6)",
                   backdropFilter: "blur(28px) saturate(170%)",
                   WebkitBackdropFilter: "blur(28px) saturate(170%)",
                   display: "flex", alignItems: "center",
                   justifyContent: "center", padding: 16 }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{ ...glass("chrome"), width: "100%", maxWidth: 440,
                     borderRadius: 28, padding: "16px 14px 18px",
                     maxHeight: "86vh", display: "flex", flexDirection: "column",
                     boxShadow: `${glass("chrome").boxShadow}, ${depth(3).boxShadow}` }}
          >
            <div style={{ display: "flex", alignItems: "center",
                          justifyContent: "space-between", marginBottom: 14 }}>
              <button
                onClick={() => setShowCatModal(false)}
                aria-label="סגור"
                style={{ ...glass("chip"), borderRadius: "50%", width: 38, height: 38,
                         display: "flex", alignItems: "center", justifyContent: "center",
                         cursor: "pointer", color: colors.text, flexShrink: 0 }}
              >
                <X size={18} />
              </button>
              <div style={{ fontSize: 19, fontWeight: 800, color: colors.text,
                            letterSpacing: "-0.01em" }}>
                {catName(selectedCategory)}
              </div>
              <span style={{ width: 38, flexShrink: 0 }} />
            </div>

            <div style={{ overflowY: "auto", display: "flex", flexDirection: "column",
                          gap: 8, paddingBottom: 2 }}>
              {allCategories.map(cat => {
                const isActive = cat === selectedCategory;
                return (
                  <button
                    key={cat}
                    onClick={() => { setSelectedCategory(cat);
                                     if (cat === "היסטוריה") refreshHistory();
                                     setShowCatModal(false); }}
                    style={{
                      display: "flex", alignItems: "center", gap: 11,
                      width: "100%", padding: "13px 16px", cursor: "pointer",
                      fontFamily: "inherit", textAlign: "start",
                      borderRadius: radius.pill, border: "none",
                      fontSize: 15.5, fontWeight: isActive ? 800 : 600,
                      color: isActive ? "#fff" : colors.textSecondary,
                      background: isActive
                        ? "linear-gradient(95deg, #FF4FB8 0%, #7E5BFF 52%, #2FB6FF 100%)"
                        : glass("panel").background,
                      backdropFilter: isActive ? "none" : glass("panel").backdropFilter,
                      WebkitBackdropFilter: isActive ? "none" : glass("panel").backdropFilter,
                      boxShadow: isActive
                        ? "inset 0 1px 0 rgba(255,255,255,0.35), 0 8px 22px -10px rgba(126,91,255,0.75)"
                        : glass("panel").boxShadow,
                      transition: "transform 110ms ease-out",
                    }}
                  >
                    <span style={{ fontSize: 19, lineHeight: 1, flexShrink: 0 }}>
                      {CAT_ICON[cat] || "🎞️"}
                    </span>
                    <span style={{ overflow: "hidden", textOverflow: "ellipsis",
                                   whiteSpace: "nowrap" }}>{catName(cat)}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}
      <main style={{ padding: "8px 0 100px", position: "relative", zIndex: 1 }}>
        {/* "עלה עכשיו" שייך למסך הבית בלבד. בתוך קטגוריה או בחיפוש הוא מציג
            פריט שאינו קשור למה שביקשת, וגוזל את החלק העליון של המסך בדיוק
            כשמחפשים משהו מסוים. */}
        {selectedCategory === "הכל" && !searchTerm && (
          <RecentlyAddedBanner movies={movies} seriesMap={seriesMap} handleItemClick={handleItemClick} />
        )}
        <NetflixRows
          movies={movies}
          seriesMap={seriesMap}
          liveChannels={liveChannels}
          allCategories={allCategories}
          selectedCategory={selectedCategory}
          setSelectedCategory={setSelectedCategory}
          searchTerm={searchTerm}
          isDesktop={isDesktop}
          handleItemClick={handleItemClick}
          onContinueWatchingClick={handleContinueWatchingClick}
          history={history}
          user={user}
          favIds={favIds}
        />
      </main>
      {/* Telegram bubble — bottom מוגבה כדי לא להיחסם ע"י באנר הפרסומת הקבוע בתחתית */}
      {!supportOpen && (
      <div style={{ position: "fixed", bottom: 104, left: 14, zIndex: 1000, display: "flex", alignItems: "flex-end", gap: 8 }}>
        {/* פותח צ'אט באתר ולא את טלגרם. בטלגרם אין דרך לדעת מי כתב — אין
            אימייל ואין חשבון — ולכן אי אפשר לחסום מי שכותב דברים פוגעניים.
            בצ'אט כל הודעה נושאת את האימייל של השולח. */}
        <button
          onClick={() => setSupportOpen(true)}
          style={{
            // §12: "put color on a solid layer, not the translucent
            // foreground". הכפתור עצמו זכוכית, והצבע יושב על עיגול
            // אטום קטן בתוכו — כך הוא נקרא בלי לצעוק על כל המסך.
            ...glass("panel"), height: 42, padding: "0 15px 0 7px",
            borderRadius: radius.pill, display: "flex", alignItems: "center",
            justifyContent: "center", gap: 8, color: colors.text,
            cursor: "pointer", fontFamily: "inherit", flexShrink: 0,
            whiteSpace: "nowrap", ...lift,
          }}>
          {/* העיגול האטום הוא הנושא את הצבע; הזכוכית נשארת נקייה. */}
          <span style={{ width: 28, height: 28, borderRadius: "50%",
                         background: colors.primary, display: "flex",
                         alignItems: "center", justifyContent: "center",
                         flexShrink: 0 }}>
            <Send size={14} fill="white" color="white" />
          </span>
          <span style={{ fontSize: 12.5, fontWeight: 700 }}>תמיכה</span>
        </button>
      </div>
      )}
      <SupportModal open={supportOpen} onClose={() => setSupportOpen(false)} user={user} loginWithGoogle={loginWithGoogle} />

      {/* כותרת תחתונה. דפי המידע היו קיימים רק באפליקציה, ולאתר לא היה
          אליהם אפילו קישור — כלומר המבקר הראשי לא יכול היה להגיע לתנאי
          השימוש, למדיניות הפרטיות או לדרך להגיש בקשת הסרה. */}
      <footer style={{
        marginTop: 48, padding: "26px 16px 34px",
        borderTop: "1px solid rgba(255,255,255,0.07)",
        display: "flex", flexWrap: "wrap", gap: "10px 18px",
        alignItems: "center", justifyContent: "center",
      }}>
        {[["about", "אודות", "About"],
          ["terms", "תנאי שימוש", "Terms"],
          ["privacy", "פרטיות", "Privacy"],
          ["copyright", "זכויות יוצרים", "Copyright"]].map(([k, he, en]) => (
          <a key={k} href={k === "privacy" ? `${import.meta.env.BASE_URL}privacy/` : `${import.meta.env.BASE_URL}legal?doc=${k}`}
            style={{ color: "#8a9096", fontSize: 13, textDecoration: "none" }}>
            {getLanguage() === "he" ? he : en}
          </a>
        ))}
        <span style={{ color: "#4a4f54", fontSize: 12 }}>© ZOVEX</span>

        {/* יש מי שלוקח את האתר והאפליקציה וגובה עליהם כסף. מי ששילם לא
            יחשוד בכך מעצמו — הוא הרי "קנה מזובקס" — ולכן זה חייב להיות
            כתוב במקום שהוא יעבור בו, ולא רק בדף משפטי שאיש אינו פותח.
            בכותרת התחתונה: נראה תמיד, לא חוסם כלום. */}
        <div style={{
          flexBasis: "100%", textAlign: "center", marginTop: 14,
          color: "#6b7178", fontSize: 12, lineHeight: 1.7,
        }}>
          {getLanguage() === "he" ? (
            <>
              <strong style={{ color: "#8a9096" }}>ZOVEX חינמי לגמרי</strong>
              {" — אין מנוי, אין תשלום ואין גרסה בתשלום."}
              <br />
              {"מישהו גבה ממך כסף על האתר או על האפליקציה? זה לא אנחנו — "}
              <button
                onClick={() => setSupportOpen(true)}
                style={{ background: "none", border: "none", padding: 0,
                         color: "#e50914", font: "inherit", cursor: "pointer",
                         textDecoration: "underline" }}>
                כתוב לנו בתמיכה
              </button>
              {"."}
            </>
          ) : (
            <>
              <strong style={{ color: "#8a9096" }}>ZOVEX is completely free</strong>
              {" — no subscription, no payment, no paid tier."}
              <br />
              {"Someone charged you for the site or the app? That was not us — "}
              <button
                onClick={() => setSupportOpen(true)}
                style={{ background: "none", border: "none", padding: 0,
                         color: "#e50914", font: "inherit", cursor: "pointer",
                         textDecoration: "underline" }}>
                message support
              </button>
              {"."}
            </>
          )}
        </div>
      </footer>

      {/* סרגל הניווט התחתון, כמו באפליקציה. החיפוש חי כאן עכשיו. */}
      {!supportOpen && <BottomNav
        active={selectedCategory === "מועדפים" ? "fav" : "home"}
        user={user}
        onSearch={() => onOpenSearch()}
        onHome={() => { setSearchTerm(""); setSelectedCategory("הכל");
                        window.scrollTo({ top: 0, behavior: "smooth" }); }}
        onFavorites={() => setSelectedCategory("מועדפים")}
        onUser={() => { setUserMenuOpen(true); window.scrollTo({ top: 0, behavior: "smooth" }); }}
      />}
      {/* מרווח שלא יסתיר את סוף התוכן מאחורי הסרגל הצף */}
      <div style={{ height: 92 }} />
    </div>
  );
}
