import { colors, radius, depth, lift, glass, metal, flare, btnGhost } from "@/theme/tokens";
import BottomNav from "./BottomNav";
import { useState, useRef, useEffect, useCallback, useMemo, memo } from "react";
import { createPortal } from "react-dom";
import { t, getLanguage, setLanguage, catName } from '../../i18n';

// סגנון אחיד לפריטי תפריט הפרופיל — נוסף כשהתפריט גדל מפריט אחד לארבעה.
// קישור בתוך משפט: כפתור מבחינת הנגישות, קישור מבחינת המראה.
const freeLinkStyle = {
  background: "none", border: "none", padding: 0, font: "inherit",
  color: colors.silver, fontWeight: 700, cursor: "pointer", textDecoration: "underline", textUnderlineOffset: 3,
};

const menuItemStyle = {
  padding: "13px 16px", fontSize: 14, color: colors.text,
  cursor: "pointer", fontWeight: 600,
};

// catsModalBtn של האפליקציה: זכוכית, קו דק, גלולה.
const pillStyle = {
  display: "inline-flex", alignItems: "center", gap: 7,
  background: colors.glass, border: `1px solid ${colors.glassBorder}`,
  borderRadius: radius.pill, padding: "10px 18px", cursor: "pointer",
  fontFamily: "inherit", color: colors.text, fontSize: 14, fontWeight: 700,
  whiteSpace: "nowrap",
};
import { Search, Send, Eye, ChevronDown, X, Download } from "lucide-react";
import { SPIN, ls, lsSet } from "./helpers";
import { NetflixRows, HeroBanner } from "./ContentRows";
import AuroraBackdrop from "./AuroraBackdrop";
import SideMenu, { SIDE_MENU_CSS, RAIL } from "./SideMenu";
import ProfilePage, { PROFILE_CSS } from "./ProfilePage";
import ZvIcon, { categoryIconName } from "./ZvIcons";
import { detectTvFromWindow, isWideLayout } from "@/theme/tvMode";
import SupportModal from "./SupportModal";
import SearchPage from "./SearchPage";
import TabHost from "./TabHost";
import Logo from "./Logo";

// הלשוניות של הטלפון, בסדר של הסרגל התחתון. ההחלקה עוברת ביניהן.
const TABS = ["home", "search", "fav", "user", "support"];

// השורות והבאנר מצוירים מחדש רק כשהנתונים שלהם משתנים, ולא בכל מעבר בין
// לשוניות. הפונקציות מגיעות מ-useSteady ולכן תמיד מצביעות על הגרסה העדכנית.
const Rows = memo(NetflixRows);
const Hero = memo(HeroBanner);
function useSteady(fns) {
  const ref = useRef(fns); ref.current = fns;
  return useMemo(() => Object.fromEntries(Object.keys(fns).map((k) =>
    [k, (...a) => ref.current[k] && ref.current[k](...a)])), []);
}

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
  movies, allMovies, seriesMap, liveChannels, isDesktop, handleItemClick, handleContinueWatchingClick, history,
  onRemoveHistory, onClearHistory,
  favIds, onHeroPlay, onSearch = false, onLeaveSearch, ready = true,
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

  // ── פריסה רחבה: טלוויזיה, או מחשב עם עכבר ומסך רחב ──────────────────
  // באפליקציה הטלוויזיה מקבלת תפריט צד (TvSidebar) ואין לה סרגל תחתון.
  // באתר אותו דבר, וגם מחשב שולחני: סרגל תחתון של טלפון על מסך 1920
  // נראה כמו טלפון מתוח. עכבר מרחף פותח את התפריט כמו שהפוקוס פותח אותו
  // בשלט.
  const calcWide = () => isWideLayout();
  const [wide, setWide] = useState(calcWide);
  const tv = (() => { try { return detectTvFromWindow(); } catch { return false; } })();
  useEffect(() => {
    const f = () => setWide(calcWide());
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  // ── דף החשבון ─────────────────────────────────────────────────────────
  // מסך שלם, כמו ProfilePanel באפליקציה. נכנס להיסטוריה של הדפדפן
  // (‎#profile‎), כך שכפתור "חזור" בטלפון ו-Back בשלט סוגרים אותו.
  const [view, setView] = useState(() => {
    try { return window.location.hash === "#profile" ? "profile" : "home"; } catch { return "home"; }
  });
  useEffect(() => {
    const onPop = () => setView(window.location.hash === "#profile" ? "profile" : "home");
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  const openProfile = () => {
    setUserMenuOpen(false);
    if (window.location.hash !== "#profile") window.history.pushState(null, "", "#profile");
    setView("profile");
    if (wide) { try { window.scrollTo({ top: 0 }); } catch { /* ignore */ } }
  };
  const closeProfile = () => {
    if (window.location.hash === "#profile") {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    setView("home");
  };
  const pickCategory = (cat) => {
    const samePage = wide || tab === tabOf(cat);
    if (!samePage && cat !== homeCat.current) tabsApi.current?.forget(tabOf(cat));
    setSupportOpen(false);
    if (onSearch) onLeaveSearch?.();
    closeProfile();
    setSearchTerm("");
    setSelectedCategory(cat);
    if (cat === "היסטוריה") refreshHistory();
    if (!samePage) return;      // לשונית אחרת חוזרת למקום הגלילה שלה
    try { window.scrollTo({ top: 0, behavior: "smooth" }); } catch { window.scrollTo(0, 0); }
  };

  // ── הלשונית הנוכחית בטלפון ──────────────────────────────────────────
  // לא state חדש: היא נגזרת ממה שכבר קיים (מסך החיפוש, דף החשבון,
  // "מועדפים", התמיכה), ולכן כל הדרכים הקיימות להגיע למסך ממשיכות לעבוד.
  const tabsApi = useRef(null);
  const homeCat = useRef("הכל");
  if (selectedCategory !== "מועדפים") homeCat.current = selectedCategory;
  const tabOf = (cat) => (cat === "מועדפים" ? "fav" : "home");
  const tab = supportOpen ? "support" : onSearch ? "search" : view === "profile" ? "user"
            : tabOf(selectedCategory);
  const [searchFocus, setSearchFocus] = useState(onSearch ? 1 : 0);

  // מעבר בהחלקה: אותן פעולות של כפתורי הסרגל, בלי לאפס את הלשונית
  const swipeTo = (t) => {
    if (t === "support") { setSupportOpen(true); return; }
    setSupportOpen(false);
    if (t === "search") { closeProfile(); if (!onSearch) onOpenSearch(); return; }
    if (onSearch) onLeaveSearch?.();
    if (t === "user") { openProfile(); return; }
    closeProfile();
    setSelectedCategory(t === "fav" ? "מועדפים" : homeCat.current);
  };

  const steady = useSteady({ handleItemClick, onHeroPlay: onHeroPlay || handleItemClick,
                             handleContinueWatchingClick, setSelectedCategory, onRemoveHistory, onClearHistory });

  // סגירת התפריט בלחיצה מחוץ לו
  useEffect(() => {
    if (!userMenuOpen) return;
    const onClickOutside = (e) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target)) setUserMenuOpen(false);
    };
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, [userMenuOpen]);

  // גוף הדף. בפריסה רחבה הוא אחד; בטלפון כל לשונית מקבלת עותק משלה.
  const body = (pane) => {
    const profile = pane === "user";
    // הבאנר ממלא את ראש הדף והכותרת יושבת עליו, רק במסך הבית עצמו
    const category = pane === "fav" ? "מועדפים" : pane === "home" ? homeCat.current : selectedCategory;
    const hero = !profile && category === "הכל" && !searchTerm && movies.length > 0;
    return (
    <div style={{ position: "relative", isolation: "isolate" }}>
      <AuroraBackdrop />
      {/* פס עליון: ZOVEX חינמי, ומי שגבה כסף אינו אנחנו.
          למעלה ולא רק בכותרת התחתונה, כי הכותרת התחתונה יושבת מתחת
          לכל הקטלוג ורוב המבקרים לא מגיעים אליה אף פעם. מי ששילם
          למישהו על ZOVEX לא יחשוד בכך מעצמו — צריך שזה ייאמר לו. */}
      {/* ── הסרגל העליון (topBar באפליקציה) ─────────────────────────────
          הלוגו באדום, 24px, משקל 900, ריווח אותיות 7 וזוהר אדום סביבו.
          לא דביק: באפליקציה הוא חלק מראש הרשימה ונגלל איתה. */}
      <header style={{ position: hero ? "absolute" : "relative", top: 0, left: 0, right: 0, zIndex: 40,
                       display: "flex", alignItems: "center",
                       justifyContent: "space-between", gap: 10, minHeight: 66,
                       padding: tv ? "20px 32px 10px" : wide ? "16px 28px 8px" : "14px 18px 8px" }}>
        <h1 onClick={onLogoClick} className="zv-logo"
            style={{ margin: 0, cursor: "pointer", lineHeight: 1 }}><Logo size={tv ? 38 : wide ? 32 : 27} /></h1>

        <div ref={userMenuRef} style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {wide && (
            <>
              <button type="button" onClick={() => onOpenSearch()} className="zv-pill"
                aria-label="חיפוש" style={pillStyle}>
                <Search size={16} color={colors.textSecondary} />
                <span>חיפוש</span>
              </button>
              <button type="button" onClick={openProfile} aria-label="פרופיל"
                className="zv-avatar"
                style={{ width: 42, height: 42, borderRadius: "50%", padding: 0, cursor: "pointer",
                         border: `2px solid ${user ? colors.primary : colors.border}`,
                         background: colors.surfaceElevated, color: colors.textSecondary,
                         display: "flex", alignItems: "center", justifyContent: "center",
                         overflow: "hidden", fontFamily: "inherit", fontSize: 11, fontWeight: 700 }}>
                {user?.picture
                  ? <img src={user.picture} alt="" style={{ width: "100%", height: "100%", objectFit: "cover" }}
                         onError={e => e.target.style.display = "none"} />
                  : "אורח"}
              </button>
            </>
          )}
          {searchTerm && (
            <button onClick={() => setSearchTerm("")} style={{ ...pillStyle, maxWidth: 200 }}>
              <Search size={14} color={colors.textMuted} />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{searchTerm}</span>
              <span style={{ color: colors.textMuted }}>×</span>
            </button>
          )}

        </div>
      </header>

      {hero && (
        <Hero movies={movies} seriesMap={seriesMap} isDesktop={isDesktop || tv}
          onInfo={steady.handleItemClick} onPlay={steady.onHeroPlay} />
      )}

      {/* פס ההודעה: אותה הודעה כמו באפליקציה, ברצועה אדומה־כהה מתחת
          ללוגו. נסגר לחודש. */}
      {freeBar && !profile && (
        <div style={{
          position: "relative", zIndex: 2, display: "flex", alignItems: "center", gap: 12,
          margin: "4px 14px 6px", borderRadius: 22,
          padding: "11px 18px", fontSize: 13, lineHeight: 1.55, color: colors.text,
          background: "rgba(24,25,30,0.86)", border: "1px solid rgba(224,16,25,0.42)",
        }}>
          <span style={{ flex: 1 }}>
            {getLanguage() === "he" ? (
              <>
                <strong style={{ color: colors.primaryHi }}>ZOVEX חינמי לגמרי</strong>
                {" — מישהו גבה ממך כסף על ZOVEX? זה לא אנחנו. "}
                <button onClick={() => setSupportOpen(true)} style={freeLinkStyle}>כתוב לנו בתמיכה ›</button>
              </>
            ) : (
              <>
                <strong style={{ color: colors.primaryHi }}>ZOVEX is completely free</strong>
                {" — someone charged you for it? That was not us. "}
                <button onClick={() => setSupportOpen(true)} style={freeLinkStyle}>Tell support ›</button>
              </>
            )}
          </span>
          <button onClick={closeFreeBar} aria-label={getLanguage() === "he" ? "סגור" : "Close"}
            style={{ background: "none", border: "none", color: colors.textSecondary, fontSize: 20,
                     lineHeight: 1, cursor: "pointer", padding: "0 4px", flexShrink: 0 }}>×</button>
        </div>
      )}

      {profile ? (
        <ProfilePage
          user={user}
          historyCount={(history || []).length}
          onClearHistory={onClearHistory}
          onPick={pickCategory}
          onSupport={() => setSupportOpen(true)}
          loginWithGoogle={loginWithGoogle}
          onLogout={() => { closeProfile(); onLogout(); }}
          onClose={() => pickCategory("הכל")}
        />
      ) : (<>
      {/* ── שורת הקטגוריות (catsRow באפליקציה) ────────────────────────────
          צמודה לימין: צ'יפ אדום של הקטגוריה הנבחרת עם ✕, ואחריו כפתור
          הזכוכית "≡ קטגוריות". בפריסה רחבה הכפתור יורד, כי תפריט הצד
          מחליף אותו. כפתור ההורדה של האפליקציה הוא תוספת של האתר. */}
      <div style={{ position: "relative", zIndex: 2, display: "flex", alignItems: "center",
                    gap: 8, padding: tv ? "12px 32px 8px" : wide ? "10px 28px 6px" : "8px 14px 6px", flexWrap: "wrap" }}>
        {category !== "הכל" && category !== "מועדפים" && (
          <button onClick={() => pickCategory("הכל")} className="zv-chip-on"
            style={{ background: metal, border: "none",
                     borderRadius: radius.pill, padding: "10px 16px", color: colors.ink, fontSize: 13.5,
                     fontWeight: 800, cursor: "pointer", fontFamily: "inherit" }}>
            ✕&nbsp; {catName(category)}
          </button>
        )}
        {!wide && (
          <button onClick={() => setShowCatModal(true)} style={pillStyle}>
            ≡&nbsp; קטגוריות
          </button>
        )}
        <a href={`${import.meta.env.BASE_URL}app/`} style={{ ...pillStyle, marginInlineStart: "auto",
             textDecoration: "none", color: colors.textSecondary, fontSize: 13 }}>
          <Download size={15} color={colors.primaryHi} />
          <span>{getLanguage() === "he" ? "לאפליקציה" : "Get the app"}</span>
        </a>
      </div>

      {/* ── בורר הקטגוריות (catOverlay באפליקציה) ───────────────────────
          שחור 88%, רשימה ממורכזת: 22px ב-45% שקיפות, והנבחרת 26px לבנה
          ומודגשת. כפתור ✕ לבן עגול בתחתית. לרשימה יש ריפוד תחתון של 140,
          כדי שהכפתור לעולם לא יכסה את הפריט האחרון. */}
      {showCatModal && (pane === null || pane === tab) && createPortal(
        <div dir="rtl" onClick={() => setShowCatModal(false)} className="zv-catov" data-noswipe=""
          style={{ position: "fixed", inset: 0, zIndex: 1100, background: "radial-gradient(90% 45% at 50% 0%, rgba(122,8,14,0.55), transparent 70%), rgba(8,8,10,0.95)",
                   animation: "zvFadeIn 200ms ease" }}>
          <div onClick={(e) => e.stopPropagation()}
            style={{ position: "absolute", top: 0, left: 0, right: 0, bottom: 112, overflowY: "auto",
                     display: "flex", flexDirection: "column", alignItems: "center", padding: "60px 0 16px",
                     // הרשימה נגמרת מעל כפתור ה-✕, ולא רק "מרופדת" מתחתיו: ריפוד
                     // עוזר רק בגלילה עד הסוף, ובטלפון רגיל הפריט האחרון ישב
                     // מתחת לכפתור כבר בפתיחה.
                     WebkitMaskImage: "linear-gradient(to bottom, #000 calc(100% - 28px), transparent)",
                     maskImage: "linear-gradient(to bottom, #000 calc(100% - 28px), transparent)" }}>
            {allCategories.map(cat => {
              const on = cat === category;
              return (
                <button key={cat} onClick={() => { pickCategory(cat); setShowCatModal(false); }}
                  style={{ background: "none", border: "none", cursor: "pointer", fontFamily: "inherit",
                           padding: "14px 40px", width: "100%", textAlign: "center",
                           color: on ? "#fff" : "rgba(255,255,255,0.45)",
                           fontSize: on ? 26 : 22, fontWeight: on ? 800 : 400 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
                    <span style={{ color: on ? colors.primaryHi : "rgba(255,255,255,0.38)", display: "flex",
                                   filter: on ? "drop-shadow(0 0 6px rgba(255,58,60,0.55))" : "none" }}>
                      <ZvIcon name={categoryIconName(cat)} size={on ? 26 : 22} />
                    </span>
                    {catName(cat)}
                  </span>
                </button>
              );
            })}
          </div>
          <button onClick={() => setShowCatModal(false)} aria-label="סגור"
            style={{ position: "absolute", bottom: 40, left: "50%", transform: "translateX(-50%)",
                     width: 58, height: 58, borderRadius: 29, background: metal, border: "none",
                     color: colors.ink, fontSize: 22, fontWeight: 700, cursor: "pointer",
                     display: "flex", alignItems: "center", justifyContent: "center",
                     boxShadow: "0 10px 30px rgba(0,0,0,0.6)" }}>✕</button>
        </div>, document.body)}
      <main style={{ padding: tv ? "4px 18px 60px" : wide ? "4px 14px 30px" : "4px 0 30px", position: "relative", zIndex: 1 }}>
        <Rows
          movies={movies}
          allMovies={allMovies}
          seriesMap={seriesMap}
          liveChannels={liveChannels}
          allCategories={allCategories}
          selectedCategory={category}
          setSelectedCategory={steady.setSelectedCategory}
          searchTerm={searchTerm}
          isDesktop={isDesktop}
          handleItemClick={steady.handleItemClick}
          onContinueWatchingClick={steady.handleContinueWatchingClick}
          onRemoveHistory={steady.onRemoveHistory}
          onClearHistory={steady.onClearHistory}
          history={history}
          user={user}
          favIds={favIds}
        />
      </main>
      </>)}

      {/* כותרת תחתונה. דפי המידע היו קיימים רק באפליקציה, ולאתר לא היה
          אליהם אפילו קישור — כלומר המבקר הראשי לא יכול היה להגיע לתנאי
          השימוש, למדיניות הפרטיות או לדרך להגיש בקשת הסרה. */}
      <footer style={{
        marginTop: 48, padding: wide ? "26px 16px 34px" : "26px 16px 124px",
        borderTop: "1px solid rgba(255,255,255,0.07)",
        display: "flex", flexWrap: "wrap", gap: "10px 18px",
        alignItems: "center", justifyContent: "center",
      }}>
        {[["about", "אודות", "About"],
          ["terms", "תנאי שימוש", "Terms"],
          ["privacy", "פרטיות", "Privacy"],
          ["copyright", "זכויות יוצרים", "Copyright"]].map(([k, he, en]) => (
          <a key={k} href={k === "privacy" ? `${import.meta.env.BASE_URL}privacy/` : `${import.meta.env.BASE_URL}legal?doc=${k}`}
            style={{ color: colors.textSecondary, fontSize: 13, textDecoration: "none" }}>
            {getLanguage() === "he" ? he : en}
          </a>
        ))}
        <span style={{ color: colors.textMuted, fontSize: 12 }}>© ZOVEX</span>

        {/* יש מי שלוקח את האתר והאפליקציה וגובה עליהם כסף. מי ששילם לא
            יחשוד בכך מעצמו — הוא הרי "קנה מזובקס" — ולכן זה חייב להיות
            כתוב במקום שהוא יעבור בו, ולא רק בדף משפטי שאיש אינו פותח.
            בכותרת התחתונה: נראה תמיד, לא חוסם כלום. */}
        <div style={{
          flexBasis: "100%", textAlign: "center", marginTop: 14,
          color: colors.textMuted, fontSize: 12, lineHeight: 1.7,
        }}>
          {getLanguage() === "he" ? (
            <>
              <strong style={{ color: colors.textSecondary }}>ZOVEX חינמי לגמרי</strong>
              {" — אין מנוי, אין תשלום ואין גרסה בתשלום."}
              <br />
              {"מישהו גבה ממך כסף על האתר או על האפליקציה? זה לא אנחנו — "}
              <button
                onClick={() => setSupportOpen(true)}
                style={{ background: "none", border: "none", padding: 0,
                         color: colors.primaryHi, font: "inherit", cursor: "pointer",
                         textDecoration: "underline" }}>
                כתוב לנו בתמיכה
              </button>
              {"."}
            </>
          ) : (
            <>
              <strong style={{ color: colors.textSecondary }}>ZOVEX is completely free</strong>
              {" — no subscription, no payment, no paid tier."}
              <br />
              {"Someone charged you for the site or the app? That was not us — "}
              <button
                onClick={() => setSupportOpen(true)}
                style={{ background: "none", border: "none", padding: 0,
                         color: colors.primaryHi, font: "inherit", cursor: "pointer",
                         textDecoration: "underline" }}>
                message support
              </button>
              {"."}
            </>
          )}
        </div>
      </footer>

    </div>
    );
  };

  return (
    <div className={wide ? "zv-wide" : "zv-narrow"}
         style={{ minHeight: "100vh", direction: "rtl", position: "relative", isolation: "isolate",
                  background: colors.bg, paddingRight: wide ? RAIL : 0 }}>
      <style>{SPIN}{SIDE_MENU_CSS}{PROFILE_CSS}</style>
      {/* האורורה של האפליקציה: אדום, סגול וכחול בראש המסך, נגללת עם הדף */}
      {wide ? body(view === "profile" ? "user" : null) : (
        <TabHost order={TABS} tab={tab} ready={ready} apiRef={tabsApi} onSwipe={swipeTo}
          panes={{
            home: () => body("home"),
            search: () => (
              <SearchPage movies={movies} seriesMap={seriesMap} liveChannels={liveChannels}
                handleItemClick={handleItemClick} focusKey={searchFocus}
                onClose={() => (supportOpen ? setSupportOpen(false) : window.history.back())} />
            ),
            fav: () => body("fav"),
            user: () => body("user"),
            support: () => (
              <SupportModal page open={tab === "support"} onClose={() => setSupportOpen(false)}
                user={user} loginWithGoogle={loginWithGoogle} />
            ),
          }} />
      )}
      {wide && <SupportModal open={supportOpen} onClose={() => setSupportOpen(false)} user={user} loginWithGoogle={loginWithGoogle} />}

      {/* טלפון: הסרגל התחתון של האפליקציה. טלוויזיה ומחשב: תפריט הצד. */}
      {!wide && <BottomNav
        active={tab}
        user={user}
        onSearch={() => { if (tab !== "search") swipeTo("search"); setTimeout(() => setSearchFocus(k => k + 1), 250); }}
        onHome={() => pickCategory("הכל")}
        onFavorites={() => pickCategory("מועדפים")}
        onUser={() => { if (tab !== "user") swipeTo("user"); }}
        onSupport={() => setSupportOpen(true)}
      />}
      {wide && (
        <SideMenu
          categories={allCategories}
          current={view === "profile" ? null : selectedCategory}
          catName={catName}
          onPick={pickCategory}
          actions={[
            { key: "search", label: "חיפוש", glyph: <ZvIcon name="search" />, onClick: () => onOpenSearch() },
            { key: "support", label: "תמיכה", glyph: <ZvIcon name="support" />, active: supportOpen,
              onClick: () => setSupportOpen(true) },
            { key: "user", label: user ? "פרופיל" : "פרופיל והתחברות", active: view === "profile",
              glyph: user?.picture
                ? <img src={user.picture} alt="" style={{ width: 26, height: 26, borderRadius: 13 }} />
                : <ZvIcon name="user" />,
              onClick: openProfile },
          ]}
        />
      )}
    </div>
  );
}
