import { colors, radius, depth, lift, btnMetal, btnGhost } from "@/theme/tokens";
import { catName } from "../../i18n";
import { useState, useEffect, useMemo, useRef, useCallback } from "react";
import { NetflixRow, buildCardHref, useCardSize } from "./NetflixCard";
import LiveBanner from "../LiveBanner";
import { NetflixCard } from "./NetflixCard";
import { groupLiveByGenre } from "./liveGenres";
import { seriesFavId } from "./useFavorites";

// ── רשת פריטים ─────────────────────────────────────────────────────────
// קטגוריה ספציפית הוצגה עד עכשיו כשורה אופקית אחת, ו-NetflixRow טוען רק
// 20 פריטים בכל פעם. כלומר בקטגוריה עם מאות פריטים ראו עשרים, וכדי לראות
// עוד היה צריך לגלול הצידה שוב ושוב — זה מה שנראה כמו "לא מוצג הכל".
// רשת מציגה שורות רבות בבת אחת, וכפתור מפורש מוסיף עוד. כפתור ולא גלילה
// אינסופית, כי בשלט של הטלוויזיה אפשר להגיע לכפתור אבל אי אפשר "לגלול עוד".
const GRID_PAGE = 60;

function CardGrid({ title, items, isDesktop, handleItemClick }) {
  const [shown, setShown] = useState(GRID_PAGE);
  useEffect(() => { setShown(GRID_PAGE); }, [items]);

  // ── שלוש בשורה בטלפון ──────────────────────────────────────────────
  //
  // ‎auto-fill‎ עם רוחב קבוע של 143 נתן שתיים בשורה בכל טלפון מתחת ל-460
  // פיקסלים, כלומר כמעט בכולם: 143×2 + מרווח נכנס, 143×3 לא. התוצאה היא
  // שליש מהתוכן על המסך לעומת האפליקציה, שמציגה שלוש.
  //
  // הפתרון הוא לחשב את הרוחב מרוחב המסך במקום לקוות שהוא יתאים: שלוש
  // עמודות קודם, והכרטיס מקבל את מה שנשאר. היחס 1.41 הוא זה של הכרטיס
  // הקיים (143×202) ולכן הפוסטרים לא נמתחים.
  const { cardW, cardH } = useCardSize(isDesktop);
  const gap = isDesktop ? 14 : 10;
  const visible = items.slice(0, shown);

  return (
    <div style={{ padding: "0 8px 30px", direction: "rtl" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 12, padding: "0 6px" }}>
        <h2 style={{ fontSize: 20, fontWeight: 800, color: colors.text, margin: 0, letterSpacing: "0.2px" }}>{title}</h2>
        <span style={{ fontSize: 12, color: colors.textMuted }}>{items.length}</span>
      </div>
      <div style={{
        display: "grid",
        gridTemplateColumns: isDesktop
          ? `repeat(auto-fill, minmax(${cardW}px, 1fr))`
          : `repeat(3, ${cardW}px)`,
        gap,
        justifyContent: "center",
        justifyItems: "center",
      }}>
        {visible.map(item => {
          const isSer = !!item.episodes;
          return (
            <NetflixCard
              key={isSer ? "s-" + item.name : item.id}
              item={item}
              isSer={isSer}
              isLive={!!item.is_live}
              onClick={handleItemClick}
              cardW={cardW}
              cardH={cardH}
            />
          );
        })}
      </div>
      {shown < items.length && (
        <button
          onClick={() => setShown(v => v + GRID_PAGE)}
          style={{ ...btnGhost, display: "block", margin: "22px auto 0", padding: "13px 30px", fontSize: 14.5 }}
        >
          הצג עוד ({items.length - shown})
        </button>
      )}
    </div>
  );
}

function NetflixRows({ movies, allMovies, seriesMap, liveChannels, allCategories, selectedCategory, setSelectedCategory, searchTerm, isDesktop, handleItemClick, onContinueWatchingClick, onRemoveHistory, onClearHistory, history, user, favIds }) {
  const q = searchTerm.toLowerCase();

  // בנה map: קטגוריה → פריטים
  const buildItems = (cat) => {
    const regularMovies = movies.filter(m =>
      !m.series_name &&
      ((m.title || "").toLowerCase().includes(q) || (m._dub || "").toLowerCase().includes(q)) &&
      (cat === "הכל" || m.category === cat)
    );
    const seen = {};
    const seriesList = [];
    movies.forEach(m => {
      if (!m.series_name || seen[m.series_name]) return;
      const matchQ = m.series_name.toLowerCase().includes(q) || (m.title || "").toLowerCase().includes(q) || (m._dub || "").toLowerCase().includes(q);
      const matchC = cat === "הכל" || m.category === cat;
      if (matchQ && matchC) { seen[m.series_name] = true; seriesList.push(seriesMap[m.series_name]); }
    });
    return [...seriesList, ...regularMovies];
  };

  const liveItems = liveChannels.filter(ch => ch.title.toLowerCase().includes(q)).map(ch => ({ ...ch, is_live: true }));
  const hasLiveRow = (selectedCategory === "הכל" || selectedCategory === "שידורים חיים") && liveItems.length > 0;

  // קבע אילו שורות להציג לפי selectedCategory
  let rowsToShow = [];
  if (selectedCategory === "הכל") {
    // כל הקטגוריות כשורות נפרדות
    const cats = allCategories.filter(c => c !== "הכל" && c !== "שידורים חיים");
    cats.forEach(cat => {
      const items = buildItems(cat);
      if (items.length > 0) rowsToShow.push({ title: cat, cat, items, isLive: false });
    });
  }
  // קטגוריה ספציפית ושידורים חיים מטופלים למטה כרשת/כשורות ז'אנר, לא כאן.

  // שורת "המשך צפייה" — רק למחוברים עם היסטוריה
  const historyItems = user && history && history.length > 0
    ? history.slice(0, 30).map(h => {
        const found = (allMovies || movies).find(m => m.id === h.media_id) ||
          Object.values(seriesMap).flatMap(s => s.episodes).find(e => e.id === h.media_id);
        // [resume] המיקום נוסע יחד עם הפריט.
        //
        // ‎found‎ הוא הפריט מהקטלוג, ולפריט קטלוג אין ‎position‎ — זה נתון
        // היסטוריה. בלי השורה הזו ‎handleContinueWatchingClick‎ קיבל פריט
        // בלי מיקום, ‎Number.isFinite(item.position)‎ החזיר false, והנגן
        // נפתח על 0. כל שאר שרשרת ההמשכה הייתה תקינה — המיקום פשוט אבד
        // כאן, לפני שהגיע אליה.
        if (!found) return null;
        // [hist_label] עונה ופרק על הכרטיס.
        //
        // הכרטיס הציג את ‎title‎ של הפרק בלבד, ובסדרות רבות הוא זהה לכל
        // הפרקים — ולכן אי אפשר היה לדעת איפה עצרת. התווית נוספת כשדה
        // נפרד ולא דורסת את ‎title‎, שממנו נבנית הכתובת.
        const se = (found.season_number && found.episode_number)
          ? `${found.series_name || found.title} · ע׳${found.season_number} פ׳${found.episode_number}`
          : null;
        return {...found, position: h.position, duration: h.duration,
                ...(se ? {_label: se} : {})};
      }).filter(Boolean)
    : [];
  // "המשך צפייה" = רק מה שבאמת נעצר באמצע: לפחות דקה נצפתה ונשארה יותר מדקה.
  // צפייה שהסתיימה נשמרת בשרת כמיקום 0, ולכן לא מופיעה כאן כאילו צריך להמשיך.
  const continueWatchingItems = historyItems.filter(m =>
    Number(m.position) >= 60 && Number(m.duration) > 0 && Number(m.duration) - Number(m.position) > 60
  ).slice(0, 15);

  // אם בוחרים "היסטוריה" — הצג שתי שורות: המשך צפייה, ואחריה היסטוריה מלאה
  // חשוב: הבדיקה הזו חייבת להיות *לפני* ה-early-return של "לא נמצאו תוצאות"
  // למטה — כי "היסטוריה" היא טאב וירטואלי, לא קטגוריית תוכן אמיתית, אז
  // rowsToShow תמיד ריק בשבילה ובלי הסדר הזה היינו נתקעים תמיד ב"לא נמצאו
  // תוצאות" בלי להגיע לקוד שמטפל בהיסטוריה בפועל (זה בדיוק מה שקרה).
  // "מועדפים" הוא טאב וירטואלי כמו "היסטוריה" — הבדיקה חייבת להיות לפני
  // ה-early-return של "לא נמצאו תוצאות", אחרת rowsToShow הריק היה תופס.
  if (selectedCategory === "מועדפים") {
    const favItems = [], seen = new Set();
    if (favIds && favIds.size) for (const m of movies || []) {
      const s = m.series_name;
      if (s && !seen.has(s)) {
        seen.add(s);
        if (seriesMap[s] && (favIds.has(seriesFavId(s)) || (m._dub && favIds.has(seriesFavId(m._dub))))) favItems.push(seriesMap[s]);
      }
      if (favIds.has(String(m.id)) || (m._dubId && favIds.has(String(m._dubId)))) favItems.push(m);
    }
    return (
      <div style={{ paddingTop: 8 }}>
        {favItems.length > 0 ? (
          <NetflixRow title="המועדפים שלי" items={favItems} isDesktop={isDesktop}
                      handleItemClick={handleItemClick} isLiveRow={false} />
        ) : (
          <div style={{ textAlign: "center", padding: "60px 20px", color: colors.textSecondary }}>
            <p style={{ fontSize: 18 }}>אין עדיין מועדפים</p>
            <p style={{ fontSize: 13, marginTop: 8 }}>
              פתחו סרט או סדרה ולחצו על הלב, והם יופיעו כאן
            </p>
          </div>
        )}
      </div>
    );
  }

  if (selectedCategory === "היסטוריה") {
    return (
      <div style={{ paddingTop: 8 }}>
        {historyItems.length > 0 ? (
          <>
            {continueWatchingItems.length > 0 && (
              <NetflixRow title="המשך צפייה" items={continueWatchingItems} isDesktop={isDesktop} handleItemClick={onContinueWatchingClick} isLiveRow={false} onRemove={onRemoveHistory} />
            )}
            <NetflixRow title="היסטוריית צפייה" items={historyItems} isDesktop={isDesktop} handleItemClick={onContinueWatchingClick} isLiveRow={false} onRemove={onRemoveHistory} onClear={onClearHistory} />
          </>
        ) : (
          <div style={{ textAlign: "center", padding: "60px 20px", color: colors.textSecondary }}>
            <p style={{ fontSize: 18 }}>עדיין לא צפית בשום דבר</p>
            <p style={{ fontSize: 13, marginTop: 8 }}>ההיסטוריה שלך תופיע כאן</p>
          </div>
        )}
      </div>
    );
  }

  const empty = (
    <div style={{ textAlign: "center", padding: "60px 20px", color: colors.textSecondary }}>
      <p style={{ fontSize: 18 }}>לא נמצאו תוצאות</p>
    </div>
  );

  // ── שידורים חיים: שורה לכל ז'אנר ─────────────────────────────────────
  // עד עכשיו כל 102 הערוצים נדחסו לשורה אופקית אחת שטוענת 20 בכל פעם, ולכן
  // רובם היו בלתי נגישים בפועל. אין שדה ז'אנר בנתונים, אז הוא נגזר מהשם
  // (ראה liveGenres.js) — כל 102 הערוצים מסווגים.
  if (selectedCategory === "שידורים חיים") {
    const groups = groupLiveByGenre(liveItems);
    if (groups.length === 0) return empty;
    return (
      <div style={{ paddingTop: 8 }}>
        {groups.map(g => (
          <NetflixRow
            key={g.title}
            title={g.title}
            items={g.items}
            isDesktop={isDesktop}
            handleItemClick={handleItemClick}
            isLiveRow
          />
        ))}
      </div>
    );
  }

  // ── קטגוריה ספציפית: רשת ולא רצועה אופקית ────────────────────────────
  if (selectedCategory !== "הכל") {
    const items = buildItems(selectedCategory);
    if (items.length === 0) return empty;
    return (
      <div style={{ paddingTop: 8 }}>
        <CardGrid title={catName(selectedCategory)} items={items} isDesktop={isDesktop} handleItemClick={handleItemClick} />
      </div>
    );
  }

  if (!hasLiveRow && rowsToShow.length === 0) {
    return <div style={{ textAlign: "center", padding: "60px 20px", color: colors.textSecondary }}><p style={{ fontSize: 18 }}>לא נמצאו תוצאות</p></div>;
  }

  return (
    <div style={{ paddingTop: 8 }}>
      {/* "המשך צפייה" בראש מסך הבית — מה שהתחלת באתר או באפליקציה, עם פס התקדמות */}
      {selectedCategory === "הכל" && !searchTerm && continueWatchingItems.length > 0 && (
        <NetflixRow title="המשך צפייה" items={continueWatchingItems} isDesktop={isDesktop}
                    handleItemClick={onContinueWatchingClick} isLiveRow={false} onRemove={onRemoveHistory} />
      )}
      {hasLiveRow && <LiveBanner liveChannels={liveItems} onPlay={handleItemClick} isDesktop={isDesktop} />}
      {rowsToShow.map(row => (
        <NetflixRow
          key={row.title}
          title={row.title}
          items={row.items}
          isDesktop={isDesktop}
          handleItemClick={handleItemClick}
          isLiveRow={row.isLive}
          // בחירת הקטגוריה היא בדיוק מה שמחליף את מסך הבית ברשת של אותה
          // קטגוריה (ראה ה-return של selectedCategory !== "הכל" למטה), אז
          // "ראה הכל" אינו מסך חדש — הוא אותו מסך שכבר קיים.
          // הגלילה למעלה חיונית: בלעדיה הרשת החדשה נפתחת באמצע, בדיוק
          // בגובה שבו השורה ישבה, ונראית כאילו לא קרה כלום.
          onSeeAll={setSelectedCategory ? () => {
            setSelectedCategory(row.cat);
            try { window.scrollTo({ top: 0, behavior: "smooth" }); } catch { window.scrollTo(0, 0); }
          } : undefined}
        />
      ))}
    </div>
  );
}

// ── הבאנר הראשי: העתק של HeroBanner מהאפליקציה ─────────────────────────
//
// שישה הפריטים החדשים ביותר (סדרה פעם אחת בלבד), מתחלפים כל 8 שניות
// בעמעום של 400ms החוצה ו-400ms פנימה. החלקה באצבע לשני הכיוונים
// מחליפה מיד, וכך גם הנקודות. הטיימר מתאפס בכל החלפה, כדי שהחלקה ידנית
// לא "תתחרה" בסיבוב האוטומטי שיורה רגע אחריה.
//
// בטלפון זה כרטיס ברדיוס 28 עם שוליים של 14 וקו זכוכית דק. הגובה הוא
// ‎(רוחב − 28) × 1.3‎ עם תקרה של 62% מגובה המסך. בטלוויזיה זו רצועה
// במסך מלא בגובה 58% מהמסך. במחשב: כרטיס רחב, אותה תקרה.
//
// "▶ צפה" לבן עם טקסט שחור (על תמונה לא ידועה רק לבן אטום מבטיח
// ניגודיות), ו"מידע נוסף" בזכוכית.
function HeroBanner({ movies, seriesMap, onPlay, onInfo, isDesktop }) {
  const items = useMemo(() => {
    const sorted = [...movies].sort((a, b) => {
      const da = a.created_date ? new Date(a.created_date).getTime() : 0;
      const db = b.created_date ? new Date(b.created_date).getTime() : 0;
      return db - da;
    });
    const seen = {};
    return sorted.filter(m => {
      if (m.is_live) return false;
      if (m.series_name) { if (seen[m.series_name]) return false; seen[m.series_name] = true; }
      return true;
    }).slice(0, 6);
  }, [movies]);

  const [index, setIndex] = useState(0);
  const [shown, setShown] = useState(true);
  const busy = useRef(false);
  const tv = typeof document !== "undefined" && document.documentElement.hasAttribute("data-tv");

  const [vp, setVp] = useState(() => { try { return { w: window.innerWidth, h: window.innerHeight }; } catch { return { w: 390, h: 800 }; } });
  useEffect(() => {
    const f = () => setVp({ w: window.innerWidth, h: window.innerHeight });
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);

  const goTo = useCallback((next) => {
    if (busy.current) return;
    busy.current = true;
    setShown(false);
    setTimeout(() => { setIndex(next); setShown(true); busy.current = false; }, 400);
  }, []);

  useEffect(() => { setIndex(0); }, [items.length]);
  useEffect(() => {
    if (items.length < 2) return;
    const t = setTimeout(() => goTo((index + 1) % items.length), 8000);
    return () => clearTimeout(t);
  }, [items.length, index, goTo]);

  // החלקה: נמדד רק בשחרור, כמו PanResponder באפליקציה. הסף הוא
  // ‎min(80, 15% מהרוחב)‎, ורק כשהתנועה אופקית בבירור (פי 1.5 מהאנכית),
  // כדי שגלילה של הדף לא תיחטף.
  const start = useRef(null);
  const moved = useRef(false);
  const onPointerDown = (e) => { start.current = { x: e.clientX, y: e.clientY }; moved.current = false; };
  const onPointerUp = (e) => {
    const s0 = start.current; start.current = null;
    if (e.currentTarget.closest("[data-swiping]")) return;   // ההחלקה הזו כבר מחליפה לשונית
    if (!s0 || items.length < 2) return;
    const dx = e.clientX - s0.x, dy = e.clientY - s0.y;
    const th = Math.min(80, vp.w * 0.15);
    if (Math.abs(dx) < th || Math.abs(dx) < Math.abs(dy) * 1.5) return;
    moved.current = true;
    // RTL: החלקה שמאלה (dx שלילי) היא "הבא", כמו באפליקציה.
    goTo(dx < 0 ? (index + 1) % items.length : (index - 1 + items.length) % items.length);
  };

  if (items.length === 0) return null;
  const movie = items[index % items.length];
  const isSer = !!movie.series_name;
  const item = isSer ? (seriesMap[movie.series_name] || movie) : movie;
  const title = movie.series_name || movie.title;
  const year = movie.year || item.year;
  const desc = movie.description || item.description;

  // העיצוב החדש: התמונה ממלאת את כל ראש המסך ונמסה לתוך הרקע, בלי מסגרת.
  const H = tv ? Math.round(vp.h * 0.62)
          : isDesktop ? Math.min(Math.round(vp.h * 0.74), 680)
          : Math.min(Math.round(vp.w * 1.34), Math.round(vp.h * 0.7));
  const bg = movie.backdrop_url || movie.thumbnail_url;
  const big = tv || isDesktop;

  return (
    <section
      className="zv-hero"
      aria-roledescription="carousel"
      aria-label="חדש ב-ZOVEX"
      data-hero={index % items.length}
      onPointerDown={onPointerDown}
      onPointerUp={onPointerUp}
      onPointerCancel={() => { start.current = null; }}
      onClickCapture={(e) => { if (moved.current) { e.preventDefault(); e.stopPropagation(); moved.current = false; } }}
      style={{
        position: "relative", margin: "0 0 6px", height: H, overflow: "hidden",
        background: colors.bg, touchAction: "pan-y", userSelect: "none",
        contain: "paint", isolation: "isolate",
      }}
    >
      <div style={{ position: "absolute", inset: 0, opacity: shown ? 1 : 0,
                    transition: "opacity 400ms ease" }}>
        {bg ? (movie.backdrop_url ? (
          <img src={bg} alt="" draggable={false}
               style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 22%" }} />
        ) : !big ? (
          // טלפון: הפוסטר לאורך כמעט ממלא את המסגרת. מה שנחתך הוא רק התחתית,
          // שממילא נמצאת מתחת לשם ולכפתורים.
          <img src={bg} alt="" draggable={false}
               style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 0" }} />
        ) : (
          <>
            {/* פוסטר צר בלבד: שכבה מטושטשת ב-cover ממלאת את המסגרת, והתמונה
                המלאה ב-contain מעליה. כך הגודל קבוע והתמונה שלמה. */}
            <img src={bg} alt="" aria-hidden="true" draggable={false}
                 style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover",
                          filter: "blur(34px) saturate(1.15)", transform: "scale(1.2)", opacity: 0.75 }} />
            <img src={bg} alt="" draggable={false}
                 style={{ position: "absolute", top: 0, bottom: 0, left: "9%", height: "100%", width: "auto", maxWidth: "none",
                          WebkitMaskImage: "linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)",
                          maskImage: "linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)" }} />
          </>
        )) : null}

        {/* נמס לתוך רקע הדף, ולא נגמר בקו */}
        <div style={{ position: "absolute", inset: 0, background: big
          ? `linear-gradient(to top, ${colors.bg} 0%, rgba(10,10,12,0.55) 26%, rgba(10,10,12,0) 55%), linear-gradient(to left, rgba(10,10,12,0.94) 6%, rgba(10,10,12,0.5) 40%, rgba(10,10,12,0) 64%), linear-gradient(rgba(8,8,10,0.75), rgba(8,8,10,0) 20%)`
          : `linear-gradient(to top, ${colors.bg} 4%, rgba(10,10,12,0.88) 24%, rgba(10,10,12,0.45) 42%, rgba(10,10,12,0) 62%), linear-gradient(rgba(8,8,10,0.72), rgba(8,8,10,0) 22%)` }} />

        <div style={{ position: "absolute", left: 0, right: 0, bottom: 0,
                      padding: tv ? `0 ${48 + 72}px 64px 48px` : big ? "0 34px 70px" : "0 22px 34px",
                      textAlign: big ? "right" : "center", maxWidth: big ? 700 : "none", marginInlineStart: 0 }}>
          {!!year && (
            <div style={{ color: "rgba(255,255,255,0.75)", fontSize: big ? 15 : 13, fontWeight: 700, marginBottom: 4,
                          textShadow: "0 1px 4px rgba(0,0,0,0.7)" }}>{year}</div>
          )}
          <div style={{ color: colors.text, fontSize: tv ? 56 : big ? 66 : 35, fontWeight: 800, lineHeight: 1.08, letterSpacing: "-0.02em",
                        textShadow: "0 2px 14px rgba(0,0,0,0.7)", marginBottom: big ? 12 : 6, paddingBottom: 3,
                        display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
            {title}
          </div>
          {!!desc && (
            <div style={{ color: "rgba(255,255,255,0.82)", fontSize: tv ? 18 : big ? 17 : 14, lineHeight: big ? "27px" : "21px",
                          marginBottom: big ? 22 : 14, textShadow: "0 1px 4px rgba(0,0,0,0.6)",
                          display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
              {desc}
            </div>
          )}
          <div style={{ display: "flex", gap: 10, justifyContent: big ? "flex-start" : "center",
                        flexDirection: "row-reverse", ...(big ? { justifyContent: "flex-end" } : {}), marginTop: desc ? 0 : 8 }}>
            {/* "צפה" ראשון מימין: הוא הפעולה הראשית. סדר הפוקוס בקוד לא השתנה. */}
            <button type="button" className="zv-hero__info" onClick={() => onInfo(item, isSer)}
              style={{ ...btnGhost, flex: big ? "none" : 1, padding: tv ? "15px 30px" : "14px 26px", fontSize: tv ? 20 : 16 }}>מידע נוסף</button>
            <button type="button" className="zv-hero__play" onClick={() => onPlay(item, isSer)}
              style={{ ...btnMetal, flex: big ? "none" : 1, padding: tv ? "15px 38px" : "14px 34px", fontSize: tv ? 20 : 16.5 }}><span style={{ color: colors.playRed }}>▶</span>&nbsp; צפה</button>
          </div>
        </div>
      </div>

      {items.length > 1 && (
        <div style={{ position: "absolute", bottom: big ? 26 : 2, left: 0, right: 0, display: "flex",
                      justifyContent: "center", gap: 6, direction: "ltr" }}>
          {items.map((_, i) => (
            <button key={i} type="button" tabIndex={-1} aria-label={`פריט ${i + 1}`}
              onClick={() => i !== index && goTo(i)}
              style={{ padding: "10px 0", margin: 0, background: "none", border: "none", cursor: "pointer" }}>
              <span style={{ display: "block", height: 7, width: i === index ? 24 : 7, borderRadius: 4,
                             background: i === index ? colors.primaryHi : "rgba(255,255,255,0.32)",
                             transition: "width 260ms cubic-bezier(0.22,1,0.36,1), background-color 260ms ease" }} />
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export { NetflixRows, HeroBanner };
