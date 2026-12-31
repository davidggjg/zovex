import { useState, useEffect, useMemo, useRef } from "react";
import { useParams, useNavigate } from "react-router-dom";
import CustomVideoPlayer from "@/components/home/CustomVideoPlayer.jsx";
import AdminPanel from "@/components/AdminPanel.jsx";
import MovieDetail from "@/components/MovieDetail.jsx";
import SeriesView from "@/components/SeriesView.jsx";
import { useGoogleAuth, LandingScreen } from "@/components/home/Auth.jsx";
import ZovexIntro from "@/components/ZovexIntro.jsx";
import { refreshWall } from "@/components/cinemaAssets";
import HomePage from "@/components/home/HomePage.jsx";
import LiveTV from "@/components/LiveTV.jsx";
import AdminLoginScreen from "@/components/home/AdminLoginScreen.jsx";
import DonationModalView from "@/components/home/DonationModalView.jsx";
import { useWatchHistory } from "@/components/home/useWatchHistory";
import ConfirmDialog from "@/components/home/ConfirmDialog";
import { useFavorites, seriesFavId } from "@/components/home/useFavorites";
import { useApiKeyEndpoint } from "@/components/home/useApiKeyEndpoint";
import { useSlugRouting } from "@/components/home/useSlugRouting";
import { usePlayback } from "@/components/home/usePlayback";
import { useMovieLibrary } from "@/components/home/useMovieLibrary";
import SearchPage from "@/components/home/SearchPage";
import BottomNav from "@/components/home/BottomNav";
import { isWideLayout } from "@/theme/tvMode";
import { buildDubs } from "@/components/home/dubs";
import { useCategories } from "@/components/home/useCategories";
import { useIsDesktop } from "@/components/home/useIsDesktop";
import { ls, lsSet, lsDel, lsJson, SPIN } from "@/components/home/helpers";
import { useAccessCheck } from "@/components/home/useAccessCheck";
import { colors, btnMetal, btnGhost, rimmed } from "@/theme/tokens";

const SECRET_TRIGGER = "ZovexAdmin2026";

export default function Home() {
  const { user, skipped, loginWithGoogle, logout, skip } = useGoogleAuth();
  // חסימה לפי מייל. עד עכשיו אף לקוח לא שאל את /api/access, ולכן
  // כפתור החסימה בפאנל לא עשה דבר.
  const access = useAccessCheck(user?.email);
  const [introDone, setIntroDone] = useState(false);

  // הפתיח הקולנועי — משחק פעם אחת בכניסה, לפני כל השאר (בדיוק כמו באפליקציה).
  if (!introDone) {
    return <ZovexIntro onDone={() => setIntroDone(true)} />;
  }

  // חסימה: מסך במקום התוכן, לפני כל שאר המסכים. נבדק רק למי שמחובר
  // עם מייל — אורח אינו נחסם, כי אין את מי לחסום.
  if (access.blocked) return (
    <div dir="rtl" style={{ position: "fixed", inset: 0, background: `radial-gradient(90% 50% at 50% 0%, rgba(194,10,18,0.36), transparent 70%), ${colors.bg}`, zIndex: 99999,
                            display: "flex", flexDirection: "column", alignItems: "center",
                            justifyContent: "center", gap: 18, padding: 24, textAlign: "center" }}>
      <div style={{ fontSize: 54 }}>🚫</div>
      <div style={{ color: colors.text, fontSize: 25, fontWeight: 800 }}>
        הגישה שלך נחסמה
      </div>
      <p style={{ color: colors.textSecondary, fontSize: 16, lineHeight: 1.7, maxWidth: 440, margin: 0,
                  whiteSpace: "pre-wrap" }}>
        {access.message || "הגישה שלך ל-ZOVEX נחסמה."}
      </p>
      <div style={{ color: colors.textMuted, fontSize: 13.5 }}>{user?.email}</div>
      {/* אין כאן כפתור התנתקות, בכוונה. עם כפתור כזה החסימה חסרת
          ערך: הנחסם מתנתק, מתחבר עם מייל אחר, וממשיך. מי שנחסם
          נשאר חסום. פנייה אלינו היא הדרך היחידה חזרה. */}
    </div>
  );

  // מסך כניסה — הצג אם לא מחובר ולא דילג
  if (!user && !skipped) {
    return <LandingScreen onLogin={loginWithGoogle} onSkip={skip} />;
  }
  return <HomeMain user={user} onLogout={logout} isGuest={!user && skipped} loginWithGoogle={loginWithGoogle} />;
}

function HomeMain({ user, onLogout, isGuest, loginWithGoogle }) {
  const { slug, episode } = useParams();
  const navigate = useNavigate();

  const { history, saveProgress, loadProgress, saveHistory, refreshHistory, removeHistory, clearHistory } = useWatchHistory(user);

  // מחיקה מההיסטוריה: תמיד שואלים קודם, ואם השרת לא מחק אומרים את זה.
  const [ask, setAsk] = useState(null);
  const askDelete = (title, text, ok, run) => setAsk({ title, text, ok, onOk: async () => {
    if (!(await run())) setAsk({ title: "המחיקה לא הצליחה", text: "הרשימה נשארה כמו שהייתה. נסו שוב בעוד רגע." });
  } });
  const askRemoveHistory = (item) => askDelete("הסרה מהרשימה",
    `להסיר את "${item._label || item.title || "הפריט"}" מההיסטוריה ומ"המשך צפייה"? אפשר יהיה לצפות בו שוב מתי שרוצים.`,
    "הסר", () => removeHistory(item.id));
  const askClearHistory = () => askDelete("ניקוי היסטוריית הצפייה",
    "כל ההיסטוריה ו\"המשך צפייה\" יימחקו, באתר וגם באפליקציה. אי אפשר לבטל את זה.",
    "נקה הכול", clearHistory);
  const { favIds, isFavorite, toggleFavorite } = useFavorites(user);

  // ── API endpoint: /zovex/api?key=XXX ──
  const apiMode = slug === "api";
  const apiResult = useApiKeyEndpoint(slug);
  if (apiMode) {
    return (
      <pre style={{ direction: "ltr", fontFamily: "monospace", padding: 20, whiteSpace: "pre-wrap", wordBreak: "break-all", margin: 0 }}>
        {apiResult === null ? "" : JSON.stringify(apiResult)}
      </pre>
    );
  }

  // ── state ──
  const { movies, loading, complete, liveChannels, loadMovies } = useMovieLibrary();
  // ‎movies‎ הוא הקטלוג המלא (ניהול, כתובות, פרק הבא). ‎shown‎ הוא מה שמוצג
  // ברשימות: סרט/סדרה שיש להם גם מקור וגם דיבוב מופיעים בו פעם אחת.
  const { movies: shown, pairOf } = useMemo(() => buildDubs(movies), [movies]);
  // תמונות הפתיח: בחירה אקראית חדשה פעם ביום.
  useEffect(() => { if (!loading && movies.length) refreshWall(movies); }, [loading, movies]);
  const [categories, saveCats] = useCategories(movies);
  const isDesktop = useIsDesktop();
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("הכל");
  // כניסה דרך קישור: מה שבכתובת קובע, לא מה שנשאר בזיכרון מהביקור הקודם
  // (אחרת סרט ישן מופיע עד שהקישור מזוהה).
  const [selectedMovie, setSelectedMovie] = useState(() => (slug ? null : lsJson("zovex_movie")));
  const [selectedSeries, setSelectedSeries] = useState(() => (slug ? null : ls("zovex_series")));
  const [showDonation, setShowDonation] = useState(false);
  const [pendingAction, setPendingAction] = useState(null);

  // admin
  const [showAdminLogin, setShowAdminLogin] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);

  // live streams — מערך של כמה שידורים חיים במקביל, כל אחד עם שם וקישור
  // נשמרים ב-movies.json כתכנים עם category: "שידורים חיים" ו-is_live: true
  const [showLivePlayer, setShowLivePlayer] = useState(null); // האובייקט של הלייב שנפתח, או null
  const [liveChannel, setLiveChannel] = useState(null);       // דף הערוץ (לוח שידורים), לפני הנגן
  const liveActive = liveChannels.length > 0;

  const { playerMovie, setPlayerMovie, resumeSeconds, kalturaRefreshing, openWithKalturaRefresh } =
    usePlayback({ user, loadProgress, saveHistory });

  // [resume] "הדילוג למיקום השמור כבר קרה (או שאין לאן לדלג)". מתאפס
  // לכל סרט, אחרת סרט שני בסשן היה יורש את ההחלטה של הראשון.
  const resumeSettledRef = useRef(false);
  useEffect(() => { resumeSettledRef.current = false; }, [playerMovie?.id]);

  // ── effects ──
  // נקה state כשנכנסים ישירות למסך הבית (ללא slug)
  useEffect(() => {
    if (!slug) {
      setSelectedMovie(null);
      setSelectedSeries(null);
      setPlayerMovie(null);
      lsDel("zovex_movie");
      lsDel("zovex_series");
      lsDel("zovex_player");
    }
  }, []);

  useEffect(() => {
    const onPop = () => {
      if (playerMovie) { setPlayerMovie(null); window.history.pushState(null, "", window.location.href); return; }
      if (selectedSeries) { setSelectedSeries(null); window.history.pushState(null, "", window.location.href); return; }
      if (selectedMovie) { setSelectedMovie(null); window.history.pushState(null, "", window.location.href); return; }
    };
    window.history.pushState(null, "", window.location.href);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [playerMovie, selectedSeries, selectedMovie]);

  useEffect(() => {
    if (selectedMovie) document.title = `${selectedMovie.title} | ZOVEX`;
    else if (selectedSeries) document.title = `${selectedSeries} | ZOVEX`;
    else document.title = "ZOVEX - סדרות וסרטים לצפייה ישירה";
  }, [selectedMovie, selectedSeries]);

  useEffect(() => { selectedMovie ? lsSet("zovex_movie", JSON.stringify(selectedMovie)) : lsDel("zovex_movie"); }, [selectedMovie]);
  useEffect(() => { selectedSeries ? lsSet("zovex_series", selectedSeries) : lsDel("zovex_series"); }, [selectedSeries]);

  useEffect(() => {
    if (searchTerm === SECRET_TRIGGER) { setSearchTerm(""); setShowAdminLogin(true); }
  }, [searchTerm]);

  // ── derived ──
  const seriesMap = useMemo(() => {
    const map = {};
    movies.forEach(m => {
      if (!m.series_name) return;
      if (!map[m.series_name]) map[m.series_name] = { name: m.series_name, thumbnail_url: m.thumbnail_url, description: m.description, category: m.category, custom_slug: m.custom_slug, episodes: [] };
      map[m.series_name].episodes.push(m);
    });
    return map;
  }, [movies]);

  // הפרק הבא בסדרה, אחרי הפרק שמנגן כרגע (null אם זה סרט בודד או שאין פרק אחרי)
  const nextEpisode = useMemo(() => {
    if (!playerMovie?.series_name) return null;
    const series = seriesMap[playerMovie.series_name];
    if (!series) return null;
    const sorted = [...series.episodes].sort((a, b) => (a.season_number || 1) - (b.season_number || 1) || (a.episode_number || 0) - (b.episode_number || 0));
    const idx = sorted.findIndex(e => e.id === playerMovie.id);
    if (idx === -1 || idx === sorted.length - 1) return null;
    return sorted[idx + 1];
  }, [playerMovie, seriesMap]);

  const allCategories = useMemo(() => {
    const from = movies.map(m => m.category).filter(Boolean);
    // "שידורים חיים" מסוננת מכאן כי היא נוספת בנפרד למטה — כדי למנוע כפילות
    const base = ["הכל", ...new Set([...categories, ...from])].filter(c => c !== "שידורים חיים");
    let result = liveActive ? [...base, "שידורים חיים"] : base;
    // "היסטוריה" מוצגת רק למשתמשים מחוברים
    if (user) result = [...result, "היסטוריה"];
    return result;
  }, [movies, categories, liveActive, user]);

  // ── handlers ──
  // המשך צפייה / היסטוריה — קליק פותח את הנגן ישירות בדיוק בשנייה שנשמרה,
  // בלי לעבור קודם דרך מסך הפרטים ולחצן "המשך לצפייה" נוסף
  // [resume_ask] מיקום שמור לכל פריט, מתוך ההיסטוריה שכבר נטענה.
  //
  // ‎/api/history‎ מחזיר ‎position‎ ו-‎duration‎ לכל רשומה, ולכן אין צורך
  // בקריאת רשת נוספת כדי לדעת אם יש מאיפה להמשיך. ההיסטוריה מכסה את
  // הפריטים האחרונים, וזה בדיוק מה ש"המשך צפייה" אמור לכסות.
  const progressById = useMemo(() => {
    const m = {};
    for (const h of history || []) {
      if (h && h.media_id && Number.isFinite(h.position)) {
        m[h.media_id] = {position: h.position, duration: h.duration || 0};
      }
    }
    return m;
  }, [history]);

  const [resumeAsk, setResumeAsk] = useState(null);

  const fmtTime = (sec) => {
    const t = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), x = t % 60;
    const p = n => String(n).padStart(2, "0");
    return h ? `${h}:${p(m)}:${p(x)}` : `${m}:${p(x)}`;
  };

  // [resume_ask] נקודת הכניסה היחידה לנגן.
  //
  // קודם כל מסלול פתח ישירות: כפתור ההפעלה בדף הסרט, לחיצה על פרק
  // בסדרה, ולחיצה מההיסטוריה — וכל אחד התנהג אחרת. רק מסלול ההיסטוריה
  // העביר מיקום, ולכן "המשך צפייה" עבד רק משם. עכשיו כולם עוברים כאן.
  const playItem = (item, knownPos = null) => {
    if (!item) return;
    const saved = Number.isFinite(knownPos)
      ? {position: knownPos, duration: item.duration || 0}
      : progressById[item.id];
    const pos = saved && saved.position;
    // פחות מדקה אינו "המשך צפייה", וסיום כמעט מלא אומר שהפריט נצפה —
    // בשני המקרים שאלה כאן היא הטרדה.
    const nearEnd = saved && saved.duration && pos > saved.duration - 60;
    if (Number.isFinite(pos) && pos > 60 && !nearEnd) {
      setResumeAsk({item, position: pos});
      return;
    }
    openWithKalturaRefresh(item, 0);
  };

  const handleContinueWatchingClick = (item) => {
    const action = () => {
      if (item.series_name) setSelectedSeries(item.series_name);
      else setSelectedMovie(item);
      // [resume] המיקום מועבר **בלחיצה עצמה**, מהפריט שכבר בידנו.
      //
      // קודם נקרא כאן ‎openWithKalturaRefresh(item)‎ בלי מיקום, ולכן
      // הנגן נפתח על 0 ובמקביל יצאה קריאה ל-/api/progress. הדילוג
      // המאוחר חל רק אם התשובה הקדימה את שתי השניות הראשונות של
      // הנגינה — וברשת איטית היא לא, והסרט התחיל מההתחלה. זה הדיווח.
      //
      // ‎/api/history‎ מחזיר עכשיו ‎position‎ לכל פריט (ראה
      // fix_history_resume.py בשרת), ולכן אין יותר קריאה שנייה ואין
      // תחרות. שרת שעוד לא עודכן אינו שולח את השדה, ואז ‎null‎ מחזיר
      // את ההתנהגות הקודמת — כלומר זה נופל אחורה ולא נשבר.
      // [resume_ask] גם מההיסטוריה שואלים, ולא מדלגים בשקט.
      playItem(item, Number.isFinite(item.position) ? item.position : null);
    };
    setPendingAction(() => action); setShowDonation(true);
  };

  // הכתובת של סרט, או של סדרה מתוך seriesMap (שיש לה ‎name‎ ולא ‎title‎)
  const slugOf = item => item.custom_slug || (item.name
    ? encodeURIComponent(item.name.replace(/ /g, "-"))
    : encodeURIComponent((item.title || "").replace(/ /g, "-")) + "-" + item.id.slice(0, 6));

  // מעבר בין מתורגם למדובב. גם הכתובת מתחלפת, כדי שרענון ושיתוף ישמרו
  // על הגרסה שנבחרה. ‎replace‎ — כדי ש"חזור" יצא מהדף ולא יעבור בין גרסאות.
  const selectSeriesVersion = name => {
    navigate(`/${slugOf(seriesMap[name])}`, { replace: true });
    setSelectedSeries(name);
  };
  const selectMovieVersion = item => {
    navigate(`/${slugOf(item)}`, { replace: true });
    setSelectedMovie(item);
  };

  const handleItemClick = (item, isSer) => {
    const action = () => {
      if (item.is_live) {
        const slug = item.custom_slug || encodeURIComponent((item.title || item.name || "").replace(/ /g, "-"));
        navigate(`/live/${slug}`);
        // דף הערוץ, לא הנגן. LiveTV.jsx קיים מאז שהוא נכתב אבל מעולם לא
        // רונדר בשום מקום (נבדק בכל ההיסטוריה שלו) — הקומיט שיצר אותו
        // מסומן WIP. לכן באתר לחיצה על ערוץ קפצה ישר לנגן, בעוד שבאפליקציה
        // LiveChannelModal הראה לוח שידורים. הנגן נפתח עכשיו רק מהכפתור
        // שבתוך הדף.
        setLiveChannel(item);
        return;
      }
      if (isSer) {
        navigate(`/${slugOf(item)}`); setSelectedSeries(item.name);
      } else {
        navigate(`/${slugOf(item)}`); setSelectedMovie(item);
      }
    };
    setPendingAction(() => action); setShowDonation(true);
  };

  // "▶ צפה" בבאנר הראשי: סרט מתחיל לנגן מיד, כמו onPlay באפליקציה.
  // סדרה נפתחת בדף שלה, כי אין "פרק" אחד שנכון לנגן ממנה.
  const handleHeroPlay = (item, isSer) => {
    if (isSer || item.is_live) return handleItemClick(item, isSer);
    setPendingAction(() => () => playItem(item));
    setShowDonation(true);
  };

  const onLogoClick = () => {
    setSelectedMovie(null);
    setSelectedSeries(null);
    setPlayerMovie(null);
    setSearchTerm("");
    setSelectedCategory("הכל");
    lsDel("zovex_movie");
    lsDel("zovex_series");
    lsDel("zovex_player");
    navigate("/");
  };

  // מזהה איזה סרט/סדרה לפתוח לפי ה-slug שבכתובת
  useSlugRouting(movies, slug, episode, setSelectedSeries, setSelectedMovie, openWithKalturaRefresh);

  // כתובת מהצורה /live/שם-הערוץ — פותחת את **דף הערוץ**, לא את הנגן.
  //
  // קודם זה קרא ל-setShowLivePlayer, וזה גם מה שביטל בפועל את דף הערוץ:
  // לחיצה על ערוץ במסך הבית עושה navigate ל-/live/<slug>, האפקט הזה נדלק
  // מיד, והנגן נפתח מעל הדף לפני שהצופה ראה משהו. עכשיו שני המסלולים —
  // לחיצה וקישור ישיר — מגיעים לאותו מקום, והנגן נפתח רק מהכפתור.
  useEffect(() => {
    if (slug !== "live" || !episode || !liveChannels.length) return;
    const found = liveChannels.find(ch =>
      ch.custom_slug === episode || encodeURIComponent((ch.title || "").replace(/ /g, "-")) === episode
    );
    if (found) setLiveChannel(found);
  }, [slug, episode, liveChannels]);

  // מסך הבית. פונקציה אחת לשתי הכתובות ("/" ו-"/search"), כדי ש-React ישמור
  // על אותו HomePage במעבר ביניהן והלשוניות יישארו טעונות.
  const homeTree = (resumeModal, donationModal) => (
    <>
      {resumeModal}
      {donationModal || (showDonation && !showAdmin && slug === "search"
        ? <DonationModalView onContinue={() => { setShowDonation(false); pendingAction && pendingAction(); }} /> : null)}

      {/* ── Live Player — נפתח מתוך קטגוריית "שידורים חיים", דרך אותו נגן מאוחד כמו כל שאר התוכן ── */}
      {showLivePlayer && (
        <CustomVideoPlayer
          movie={{ ...showLivePlayer, is_live: true }}
          // סגירת הנגן מחזירה לדף הערוץ, לא למסך הבית — הצופה בא משם
          // ורוצה לראות מה משודר בהמשך. רק אם הגיע לנגן בלי לעבור בדף
          // (למשל מקישור ישיר) חוזרים הביתה.
          onClose={() => {
            setShowLivePlayer(null);
            if (!liveChannel) window.history.replaceState(null, "", import.meta.env.BASE_URL);
          }}
        />
      )}

      <HomePage
        user={user}
        onLogout={onLogout}
        loginWithGoogle={loginWithGoogle}
        searchTerm={searchTerm}
        setSearchTerm={setSearchTerm}
        selectedCategory={selectedCategory}
        setSelectedCategory={setSelectedCategory}
        allCategories={allCategories}
        refreshHistory={refreshHistory}
        onOpenSearch={() => navigate("/search")}
        onSearch={slug === "search"}
        onLeaveSearch={() => navigate("/")}
        ready={!loading}
        onLogoClick={onLogoClick}
        movies={shown}
        allMovies={movies}
        seriesMap={seriesMap}
        liveChannels={liveChannels}
        favIds={favIds}
        isDesktop={isDesktop}
        handleItemClick={handleItemClick}
        onHeroPlay={handleHeroPlay}
        handleContinueWatchingClick={handleContinueWatchingClick}
        history={history}
        onRemoveHistory={askRemoveHistory}
        onClearHistory={askClearHistory}
      />
      {ask && <ConfirmDialog key={ask.title} {...ask} onClose={() => setAsk(null)} />}
    </>
  );

  // ── early returns ──
  // ── דף החיפוש ──
  // כמו מסך החיפוש באפליקציה: מסך משלו, ולא שכבה מעל דף הבית. הניווט
  // דרך ה-URL כדי שכפתור "חזור" של הדפדפן יעבוד כמצופה.
  // בטלפון החיפוש הוא אחת הלשוניות של HomePage (כדי שאפשר יהיה להחליק אליו
  // וממנו); במחשב ובטלוויזיה הוא נשאר מסך נפרד.
  if (slug === "search" && !isWideLayout()) return homeTree(null, null);
  if (slug === "search") {
    return (
      <>
      <SearchPage
        movies={shown}
        seriesMap={seriesMap}
        liveChannels={liveChannels}
        handleItemClick={handleItemClick}
        onClose={() => navigate(-1)}
      />
      {/* באפליקציה הסרגל התחתון נשאר גם במסך החיפוש */}
      {!isWideLayout() && (
        <BottomNav active="search" user={user}
          onSearch={() => {}}
          onHome={() => { setSearchTerm(""); setSelectedCategory("הכל"); navigate("/"); }}
          onFavorites={() => { setSelectedCategory("מועדפים"); navigate("/"); }}
          onUser={() => navigate("/")}
          onSupport={() => navigate("/")} />
      )}
      {/* חלון "המשך" חייב להיות מצויר גם כאן: handleItemClick דוחה את
          הפתיחה עד הלחיצה עליו, והוא הוגדר רק אחרי ההחזרה המוקדמת הזו —
          כך שלחיצה על תוצאת חיפוש לא עשתה כלום. */}
      {showDonation && !showAdmin && (
        <DonationModalView onContinue={() => { setShowDonation(false); pendingAction && pendingAction(); }} />
      )}
      </>
    );
  }

  if (kalturaRefreshing) return (
    <div style={{ position: "fixed", inset: 0, background: "#000", zIndex: 9999, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 20 }}>
      <style>{SPIN}</style>
      <div style={{ width: 56, height: 56, border: "4px solid rgba(255,255,255,0.15)", borderTop: `4px solid ${colors.primary}`, borderRadius: "50%", animation: "spin 0.9s linear infinite" }} />
      <p style={{ color: "#fff", fontSize: 16, margin: 0 }}>מכין סרטון...</p>
    </div>
  );

  if (playerMovie) return (
    <CustomVideoPlayer
      movie={playerMovie}
      startTime={resumeSeconds}
      onProgress={(pos, dur) => {
        // [resume] אין שמירה לפני שהדילוג למיקום השמור קרה.
        //
        // זה היה ‎saveProgress(id, pos, dur)‎ בלי שום תנאי, וזה הרס את
        // הנתון: מי שצפה עד 45:00 ולחץ שוב, קיבל נגן שנפתח ב-0, והטיק
        // הראשון אחרי שנייה שמר 1.0 **במקום** 2700. המיקום האמיתי נמחק
        // לפני שהספיקו להשתמש בו, ולכן "מתחיל מההתחלה" חזר על עצמו גם
        // אחרי שתיקנתי את צד הטעינה.
        //
        // נמדד ב-progress.json שבשרת: רוב 203 המיקומים השמורים היו
        // 1, 10, 14, 17, 21, 26 — כלומר "כמה שניות אחרי הפתיחה" ולא
        // "איפה הצופה הפסיק".
        //
        // כל עוד יש יעד חזרה ולא הגענו אליו, הטיק הזה הוא רעש של
        // לפני-הדילוג. ברגע שעברנו אותו (או שאין יעד) הכל נשמר כרגיל,
        // כולל גרירה יזומה אחורה.
        if (!resumeSettledRef.current) {
          if (resumeSeconds > 1 && pos < resumeSeconds - 10) return;
          resumeSettledRef.current = true;
        }
        if (pos <= 5 && dur > 0 && pos / dur < 0.9) return;  // רעש פתיחה
        saveProgress(playerMovie.id, pos, dur);
      }}
      onClose={() => setPlayerMovie(null)}
      onNextEpisode={nextEpisode ? () => openWithKalturaRefresh(nextEpisode) : undefined}
      nextEpisodeLabel={nextEpisode ? (nextEpisode.episode_title || `פרק ${nextEpisode.episode_number}`) : undefined}
    />
  );

  // כניסה ישירה לקישור (מגוגל / וואטסאפ): ה-800 הראשונים הם רק החדשים, וסרט
  // ישן לא נמצא בהם. בלי ההמתנה הזו הצופה ראה את מסך הבית, ולפעמים — תלוי
  // מתי הגיע הקטלוג המלא — הסרט נפתח מאוחר יותר. עכשיו: "טוען" עד שהפריט
  // נמצא, או עד שהקטלוג המלא הגיע.
  const waitingForDeepLink = !!slug && !["search", "api", "live"].includes(slug)
    && !complete && !selectedMovie && !selectedSeries && !playerMovie;

  if (loading || waitingForDeepLink) return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100vh", background: colors.bg }}>
      <style>{SPIN}</style>
      <div style={{ textAlign: "center" }}>
        <div style={{ width: 50, height: 50, border: "4px solid rgba(255,255,255,0.13)", borderTop: `4px solid ${colors.primary}`, borderRadius: "50%", animation: "spin 1s linear infinite", margin: "0 auto 15px" }} />
        <p style={{ color: colors.textSecondary }}>טוען...</p>
      </div>
    </div>
  );

  if (showAdminLogin) return (
    <AdminLoginScreen
      onSuccess={() => { setShowAdminLogin(false); setShowAdmin(true); setShowDonation(false); }}
      onCancel={() => setShowAdminLogin(false)}
    />
  );

  // ── donation modal ──
  const donationModal = showDonation && !showAdmin
    ? <DonationModalView onContinue={() => { setShowDonation(false); pendingAction && pendingAction(); }} />
    : null;

  // ── admin panel ──
  if (showAdmin) return (
    <AdminPanel
      movies={movies}
      seriesMap={seriesMap}
      liveChannels={liveChannels}
      categories={categories}
      saveCats={saveCats}
      loadMovies={loadMovies}
      onClose={() => setShowAdmin(false)}
    />
  );

  // [resume_ask] הדיאלוג מרונדר בכל ענף render, כי לדף הסרט ולדף הסדרה
  // יש return מוקדם משלהם — בלעדיו הוא היה מופיע רק במסך הבית.
  const resumeModal = resumeAsk ? (
    <div style={{position: "fixed", inset: 0, zIndex: 99999, background: "rgba(6,6,8,0.82)", backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)",
                 display: "flex", alignItems: "center", justifyContent: "center",
                 padding: 20, direction: "rtl"}}
         onClick={() => setResumeAsk(null)}>
      <div onClick={e => e.stopPropagation()} className="zv-pop"
           style={{...rimmed(colors.surface), borderRadius: 34, padding: "26px 24px 22px",
                   maxWidth: 380, width: "100%", textAlign: "center",
                   boxShadow: "0 40px 80px -20px #000"}}>
        <div style={{fontSize: 21, fontWeight: 800, color: colors.text, marginBottom: 6}}>
          להמשיך מאיפה שעצרת?
        </div>
        <div style={{fontSize: 15, lineHeight: 1.6, color: colors.textSecondary, marginBottom: 20}}>
          {resumeAsk.item._label || resumeAsk.item.title || resumeAsk.item.name}
          <br />עצרת ב-{fmtTime(resumeAsk.position)}
        </div>
        <button onClick={() => { const a = resumeAsk; setResumeAsk(null);
                                 openWithKalturaRefresh(a.item, a.position); }}
                style={{...btnMetal, width: "100%", padding: "15px", fontSize: 16}}>
          <span style={{color: colors.playRed}}>▶</span> המשך מ-{fmtTime(resumeAsk.position)}
        </button>
        <button onClick={() => { const a = resumeAsk; setResumeAsk(null);
                                 openWithKalturaRefresh(a.item, 0); }}
                style={{...btnGhost, width: "100%", padding: "14px", marginTop: 10, fontSize: 15}}>
          התחל מההתחלה
        </button>
      </div>
    </div>
  ) : null;

  // ── Series page ──
  // הלב הוא של המקור. מי ששמר את הסדרה המדובבת: הלב מלא, ולחיצה מסירה אותה
  const seriesPair = selectedSeries && pairOf.get("s:" + selectedSeries);
  const mainSeries = seriesPair ? seriesPair.sub : selectedSeries;
  const favSeries = seriesPair && isFavorite(seriesFavId(seriesPair.dub)) && !isFavorite(seriesFavId(mainSeries))
    ? seriesPair.dub : mainSeries;
  if (selectedSeries) return (
    <>{resumeModal}<SeriesView
      seriesName={selectedSeries}
      seriesMap={seriesMap}
      pair={seriesPair}
      isFavorite={isFavorite(seriesFavId(favSeries))}
      onToggleFavorite={user?.id ? () => toggleFavorite({ id: seriesFavId(favSeries), title: favSeries,
        thumbnail_url: seriesMap[favSeries]?.thumbnail_url }) : null}
      onSelectVersion={selectSeriesVersion}
      onEpisodePlay={playItem}
      // BASE_URL ולא "/zovex/" קשיח: הבסיס הוא /zovex/ ב-GitHub Pages
      // ו-/ בשרת. הכתובת הקשיחה הפכה סגירת דף בשרת לכתובת שמחזירה 404
      // ברענון.
      onClose={() => { setSelectedSeries(null); window.history.replaceState(null, "", import.meta.env.BASE_URL); }}
    /></>
  );

  // ── דף ערוץ חי: פוסטר, כפתור צפייה, ומתחתיו לוח השידורים ──
  //
  // early return כמו SeriesView ו-MovieDetail, ולא שכבה בתוך ה-return
  // הראשי: הרכיב מצייר עמוד שלם, וכשהוא רונדר לצד מסך הבית הוא נדחף לסוף
  // הזרימה ונחת מתחת לכל התוכן — הדף נראה ריק עם כפתור סגירה בלבד.
  //
  // התנאי כולל !showLivePlayer כדי שלחיצה על "צפה" תמשיך ל-return הראשי,
  // ששם הנגן מרונדר.
  if (liveChannel && !showLivePlayer) return (
    <LiveTV
      channel={liveChannel}
      onPlay={(ch) => setShowLivePlayer(ch)}
      onClose={() => { setLiveChannel(null); window.history.replaceState(null, "", import.meta.env.BASE_URL); }}
    />
  );

  // ── Movie page ──
  // הדף והלב הם של המקור; רק מה שמתנגן משתנה לפי הגרסה שנבחרה.
  const moviePair = selectedMovie && pairOf.get("m:" + selectedMovie.id);
  const pageMovie = moviePair ? moviePair.sub : selectedMovie;
  // מי ששמר במועדפים את המדובב לפני האיחוד: הלב מלא, ולחיצה מסירה אותו
  const favMovie = moviePair && isFavorite(moviePair.dub.id) && !isFavorite(pageMovie.id) ? moviePair.dub : pageMovie;
  if (selectedMovie) return (
    <>{resumeModal}<MovieDetail
      movie={pageMovie}
      movies={shown}
      hasDub={!!moviePair}
      dubbed={!!moviePair && selectedMovie.id === moviePair.dub.id}
      onSelectVersion={d => selectMovieVersion(d ? moviePair.dub : moviePair.sub)}
      onPlay={() => playItem(selectedMovie)}
      onClose={() => { setSelectedMovie(null); window.history.replaceState(null, "", import.meta.env.BASE_URL); }}
      onSelectMovie={setSelectedMovie}
      isFavorite={isFavorite(favMovie.id)}
      onToggleFavorite={user?.id ? () => toggleFavorite(favMovie) : null}
    /></>
  );

  // ── Home grid ──
  return homeTree(resumeModal, donationModal);
}
