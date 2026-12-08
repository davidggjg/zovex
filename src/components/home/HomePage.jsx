import { colors, radius, depth, lift, glass } from "@/theme/tokens";
import BottomNav from "./BottomNav";
import { useState, useRef, useEffect, useCallback } from "react";
import { t, getLanguage, setLanguage, catName } from '../../i18n';

// סגנון אחיד לפריטי תפריט הפרופיל — נוסף כשהתפריט גדל מפריט אחד לארבעה.
// קישור בתוך משפט: כפתור מבחינת הנגישות, קישור מבחינת המראה.
const freeLinkStyle = {
  background: "none", border: "none", padding: 0, font: "inherit",
  color: "#8AB4F8", fontWeight: 700, cursor: "pointer",
};

const menuItemStyle = {
  padding: "13px 16px", fontSize: 14, color: colors.text,
  cursor: "pointer", fontWeight: 600,
};

// catsModalBtn של האפליקציה: זכוכית, קו דק, גלולה.
const pillStyle = {
  display: "inline-flex", alignItems: "center", gap: 7,
  background: colors.glass, border: `1px solid ${colors.glassBorder}`,
  borderRadius: radius.pill, padding: "8px 14px", cursor: "pointer",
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
  favIds, onHeroPlay,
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
    try { window.scrollTo({ top: 0 }); } catch { /* ignore */ }
  };
  const closeProfile = () => {
    if (window.location.hash === "#profile") {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    setView("home");
  };
  const pickCategory = (cat) => {
    closeProfile();
    setSearchTerm("");
    setSelectedCategory(cat);
    if (cat === "היסטוריה") refreshHistory();
    try { window.scrollTo({ top: 0, behavior: "smooth" }); } catch { window.scrollTo(0, 0); }
  };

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
    <div className={wide ? "zv-wide" : "zv-narrow"}
         style={{ minHeight: "100vh", direction: "rtl", position: "relative", isolation: "isolate",
                  background: colors.bg, paddingRight: wide ? RAIL : 0 }}>
      <style>{SPIN}{SIDE_MENU_CSS}{PROFILE_CSS}</style>
      {/* האורורה של האפליקציה: אדום, סגול וכחול בראש המסך, נגללת עם הדף */}
      <AuroraBackdrop />
      {/* פס עליון: ZOVEX חינמי, ומי שגבה כסף אינו אנחנו.
          למעלה ולא רק בכותרת התחתונה, כי הכותרת התחתונה יושבת מתחת
          לכל הקטלוג ורוב המבקרים לא מגיעים אליה אף פעם. מי ששילם
          למישהו על ZOVEX לא יחשוד בכך מעצמו — צריך שזה ייאמר לו. */}
      {/* ── הסרגל העליון (topBar באפליקציה) ─────────────────────────────
          הלוגו באדום, 24px, משקל 900, ריווח אותיות 7 וזוהר אדום סביבו.
          לא דביק: באפליקציה הוא חלק מראש הרשימה ונגלל איתה. */}
      <header style={{ position: "relative", zIndex: 40, display: "flex", alignItems: "center",
                       justifyContent: "space-between", gap: 10,
                       padding: tv ? "20px 32px 10px" : "14px 16px 8px" }}>
        <h1 onClick={onLogoClick} className="zv-logo"
            style={{ color: colors.primary, fontSize: tv ? 34 : 24, fontWeight: 900,
                     letterSpacing: tv ? 10 : 7, margin: 0, cursor: "pointer", lineHeight: 1.2,
                     textShadow: `0 0 14px ${colors.glowRed}` }}>ZOVEX</h1>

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
                style={{ width: 36, height: 36, borderRadius: "50%", padding: 0, cursor: "pointer",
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

      {/* פס ההודעה: אותה הודעה כמו באפליקציה, ברצועה אדומה־כהה מתחת
          ללוגו. נסגר לחודש. */}
      {freeBar && view === "home" && (
        <div style={{
          position: "relative", zIndex: 2, display: "flex", alignItems: "center", gap: 12,
          padding: "10px 16px", fontSize: 13, lineHeight: 1.55, color: colors.text,
          background: "rgba(229,9,36,0.10)",
          borderTop: "1px solid rgba(229,9,36,0.35)", borderBottom: "1px solid rgba(229,9,36,0.35)",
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

      {view === "profile" ? (
        <ProfilePage
          user={user}
          historyCount={(history || []).length}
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
                    gap: 8, padding: tv ? "12px 32px 8px" : "10px 14px 6px", flexWrap: "wrap" }}>
        {selectedCategory !== "הכל" && selectedCategory !== "מועדפים" && (
          <button onClick={() => pickCategory("הכל")} className="zv-chip-on"
            style={{ background: "rgba(229,9,36,0.18)", border: `1px solid ${colors.primary}`,
                     borderRadius: 20, padding: "6px 12px", color: colors.primary, fontSize: 13,
                     fontWeight: 700, cursor: "pointer", fontFamily: "inherit" }}>
            ✕&nbsp; {catName(selectedCategory)}
          </button>
        )}
        {!wide && (
          <button onClick={() => setShowCatModal(true)} style={{ ...pillStyle, padding: "9px 18px", fontSize: 14 }}>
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
      {showCatModal && (
        <div onClick={() => setShowCatModal(false)} className="zv-catov"
          style={{ position: "fixed", inset: 0, zIndex: 1100, background: "rgba(0,0,0,0.88)",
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
              const on = cat === selectedCategory;
              return (
                <button key={cat} onClick={() => { pickCategory(cat); setShowCatModal(false); }}
                  style={{ background: "none", border: "none", cursor: "pointer", fontFamily: "inherit",
                           padding: "14px 40px", width: "100%", textAlign: "center",
                           color: on ? "#fff" : "rgba(255,255,255,0.45)",
                           fontSize: on ? 26 : 22, fontWeight: on ? 800 : 400 }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
                    <span style={{ color: on ? colors.primaryHi : "rgba(255,255,255,0.38)", display: "flex",
                                   filter: on ? "drop-shadow(0 0 6px rgba(255,51,72,0.55))" : "none" }}>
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
                     width: 58, height: 58, borderRadius: 29, background: "#fff", border: "none",
                     color: "#000", fontSize: 22, fontWeight: 700, cursor: "pointer",
                     display: "flex", alignItems: "center", justifyContent: "center",
                     boxShadow: "0 10px 30px rgba(0,0,0,0.6)" }}>✕</button>
        </div>
      )}
      <main style={{ padding: tv ? "4px 18px 60px" : "4px 0 30px", position: "relative", zIndex: 1 }}>
        {/* הבאנר הראשי, כמו באפליקציה: רק במסך הבית ולא בתוך קטגוריה או
            חיפוש. */}
        {selectedCategory === "הכל" && !searchTerm && (
          <HeroBanner movies={movies} seriesMap={seriesMap} isDesktop={isDesktop || tv}
            onInfo={handleItemClick} onPlay={onHeroPlay || handleItemClick} />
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
      </>)}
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

      {/* טלפון: הסרגל התחתון של האפליקציה. טלוויזיה ומחשב: תפריט הצד. */}
      {!wide && !supportOpen && <BottomNav
        active={view === "profile" ? "user" : selectedCategory === "מועדפים" ? "fav" : "home"}
        user={user}
        onSearch={() => onOpenSearch()}
        onHome={() => pickCategory("הכל")}
        onFavorites={() => pickCategory("מועדפים")}
        onUser={openProfile}
        onSupport={() => setSupportOpen(true)}
      />}
      {!wide && <div style={{ height: 84 }} />}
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
