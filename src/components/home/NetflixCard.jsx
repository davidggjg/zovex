import { colors, radius, depth, lift } from "@/theme/tokens";
import React from "react";
import { Eye } from "lucide-react";

// בונה את כתובת ה-URL האמיתית של הכרטיס — בדיוק אותו נוסחה כמו ב-handleItemClick
// ב-Home.jsx, כדי שיהיה קישור <a href> אמיתי וניתן-לסריקה, לא רק onClick.
// בלי href אמיתי, גוגל לא רואה שום קישור מדף הבית לדפי הסרטים/סדרות בכלל.
function buildCardHref(item, isSer, isLive) {
  if (isLive) {
    const slug = item.custom_slug || encodeURIComponent((item.title || item.name || "").replace(/ /g, "-"));
    return `/live/${slug}`;
  }
  if (isSer) {
    const slug = item.custom_slug || encodeURIComponent((item.name || "").replace(/ /g, "-"));
    return `/${slug}`;
  }
  const slug = item.custom_slug || (encodeURIComponent((item.title || "").replace(/ /g, "-")) + "-" + (item.id || "").slice(0, 6));
  return `/${slug}`;
}

function NetflixCard({ item, isSer, isLive, onClick, cardW, cardH }) {
  // [hist_label] ‎_label‎ גובר כשהוא קיים — שורת "המשך צפייה" משתמשת בו
  // כדי להציג עונה ופרק. לא דורסים את ‎title‎ עצמו, כי ‎buildCardHref‎
  // בונה ממנו את הכתובת כשאין ‎custom_slug‎.
  const title = item._label || (isSer ? item.name : item.title);
  const href = buildCardHref(item, isSer, isLive);
  // המשך צפייה: מיקום ואורך מגיעים מהשרת (/api/history) — אותו נתון כמו באפליקציה
  const pos = Number(item.position) || 0, dur = Number(item.duration) || 0;
  const resume = !isLive && pos > 0 && dur > 0 && pos < dur
    ? { pct: Math.max(2, Math.min(100, (pos / dur) * 100)), left: dur - pos } : null;
  return (
    <a
      href={href}
      className="zv-card"
      onClick={e => { e.preventDefault(); onClick(item, isSer); }}
      style={{ flexShrink: 0, width: cardW, cursor: "pointer", direction: "rtl" }}
    >
      {/* ההרמה, הצל וטבעת המיקוד יושבים ב-CSS (‎.zv-card‎ ב-index.css) ולא
          במטפלי עכבר: בטלוויזיה אין עכבר, ו-focus-visible הוא הדרך היחידה
          שהכרטיס שהשלט עומד עליו ייראה שונה מהשאר. */}
      <div className="zv-card__art" style={{ width: cardW, height: cardH, background: isLive ? colors.surface : colors.surfaceElevated,
                 // הגבול זהה לכל כרטיס; מה שמסמן "חי" הוא הזוהר והתג,
                 // לא קו אדום עבה שמתחרה עם התמונה עצמה.
                 border: `1px solid ${colors.glassBorder}`,
                 borderRadius: radius.card,
                 // עומק אמיתי במקום מסגרת: קו פנימי בהיר בקצה העליון
                 // וצל רחב עם היסט מטה. בשידור חי מתווסף זוהר אדום.
                 ...depth(1),
                 ...(isLive ? { boxShadow: `${depth(1).boxShadow}, 0 0 26px ${colors.focusTint}` } : {}),
                 ...lift }}>
        {isLive && item.thumbnail_url ? (
          // contain ולא cover: לוגו ערוץ חייב להיראות במלואו. הרקע הרדיאלי
          // ממלא את השוליים שנוצרים סביבו כשיחס הלוגו אינו 16:9.
          <img src={item.thumbnail_url} alt={title} loading="lazy" decoding="async" style={{ width: "100%", height: "100%", objectFit: "contain", padding: 12, display: "block", background: "radial-gradient(circle at 50% 38%, #24242c 0%, #131316 100%)" }} onError={e => e.target.style.display = "none"} />
        ) : isLive ? (
          <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 8, background: "linear-gradient(135deg,#1a1a1a,#2a0a0c)" }}>
            <Eye size={30} color="#e50914" strokeWidth={2} />
            <span style={{ fontSize: 10, color: "#fff", fontWeight: 700, textAlign: "center", padding: "0 8px" }}>שידור חי</span>
          </div>
        ) : item.thumbnail_url ? (
          <img src={item.thumbnail_url} alt={title} loading="lazy" decoding="async" style={{ width: "100%", height: "100%", objectFit: "cover", display: "block" }} onError={e => e.target.style.display = "none"} />
        ) : (
          <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 28, background: "#1c1c1e", color: "#666" }}>🎬</div>
        )}
        {resume && (
          // פס התקדמות — כמה מהסרט/הפרק כבר נצפה (המשך צפייה)
          <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 4, background: "rgba(255,255,255,0.22)" }}>
            <div style={{ height: "100%", width: `${resume.pct}%`, background: colors.primary }} />
          </div>
        )}
        {isSer && !isLive && <div style={{ position: "absolute", top: 7, right: 7, background: "rgba(0,0,0,.65)", borderRadius: 7, padding: "2px 7px", fontSize: 9, color: "#fff", fontWeight: 700 }}>סדרה</div>}
        {isLive && (
          <div style={{ position: "absolute", top: 7, right: 7, background: "#e50914", borderRadius: 7, padding: "2px 7px", fontSize: 9, color: "#fff", fontWeight: 900, display: "flex", alignItems: "center", gap: 3 }}>
            <span style={{ width: 5, height: 5, borderRadius: "50%", background: "#fff", display: "inline-block", animation: "livePulseDot 1.5s ease-in-out infinite" }} />
            LIVE
          </div>
        )}
      </div>
      <div style={{ fontSize: 12, fontWeight: 700, marginTop: 6, color: "#f2f2f2", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "right", padding: "0 2px" }}>{title}</div>
      {resume && (
        <div style={{ fontSize: 10.5, color: colors.textSecondary, marginTop: 2, textAlign: "right", padding: "0 2px" }}>
          {resume.left >= 60 ? `נשארו ${Math.round(resume.left / 60)} דק׳` : "נשארה פחות מדקה"}
        </div>
      )}
    </a>
  );
}

// כמה כרטיסים נטענים ל-DOM בהתחלה בכל שורה, ומספר שמתווסף בכל "טעינה נוספת".
// בלי זה, שורה עם מאות פריטים (למשל קטגוריה שלמה) יוצרת מיד מאות תגי <img>
// בפעם אחת - כבד בטעינה ראשונית גם עם loading="lazy", כי הדפדפן עדיין בונה
// את כל האלמנטים מראש. במקום זה טוענים דף ראשון קטן ומרחיבים כשמתקרבים לסוף.
const ROW_PAGE_SIZE = 20;

// תקרה לשורה במסך הבית. בלעדיה שורה אחת יכולה להימשך למאות פריטים, ומסך
// הבית הופך לכל הקטלוג בבת אחת — בדיוק העומס שאין שום סיבה להגיש למי
// שעוד לא בחר קטגוריה. שלושים זה בערך עשר "דפיקות" של חץ, מספיק כדי
// להתרשם ולא מספיק כדי להיתקע.
//
// התקרה חלה רק כשיש ‎onSeeAll‎, כלומר רק כשיש לאן להמשיך. בלי יעד היא
// הייתה פשוט מסתירה תוכן בלי דרך להגיע אליו.
const ROW_MAX = 30;

function NetflixRow({ title, items, isDesktop, handleItemClick, isLiveRow, onSeeAll }) {
  const rowRef = React.useRef(null);
  // ערוץ חי אינו פוסטר. הלוגו שלו ריבועי או רוחבי, ומלבן 2:3 עם
  // objectFit: cover חתך אותו — זה מה שנראה כמו "מפוצל לחצי, לא רואים
  // כלום". אריח 16:9 מתאים לצורת הלוגו, ושאר הכרטיסים גדלו מעט.
  const cardW = isLiveRow ? (isDesktop ? 250 : 192) : (isDesktop ? 184 : 143);
  const cardH = isLiveRow ? (isDesktop ? 141 : 108) : (isDesktop ? 260 : 202);
  const [visibleCount, setVisibleCount] = React.useState(ROW_PAGE_SIZE);

  // הרשימה עצמה משתנה (חיפוש/קטגוריה) - איפוס לדף הראשון בכל פעם שהתוכן משתנה
  React.useEffect(() => { setVisibleCount(ROW_PAGE_SIZE); }, [items]);

  const scroll = (dir) => {
    if (!rowRef.current) return;
    const amount = cardW * 3 + 24;
    rowRef.current.scrollBy({ left: dir === "right" ? -amount : amount, behavior: "smooth" });
  };

  // השורה מוצגת ב-direction: ltr (למטה) בלי קשר לכיווניות שאר האתר, אז
  // "הקצה הרחוק" יכול להיות תחילת הגלילה או סופה בהתאם לדפדפן - בודקים את
  // שני הקצוות במקום להניח כיוון ספציפי.
  if (!items || items.length === 0) return null;

  // ‎capped‎ הוא מה שהשורה מוכנה להציג בכלל; ‎visibleCount‎ הוא כמה מתוכו
  // כבר נטען ל-DOM. הספירה בכותרת נשארת על ‎items.length‎ — המספר האמיתי,
  // כי הוא מה שמסביר למה יש "ראה הכל".
  const capped = onSeeAll ? items.slice(0, ROW_MAX) : items;
  const hasMore = onSeeAll && items.length > capped.length;

  const handleScroll = () => {
    const el = rowRef.current;
    if (!el || visibleCount >= capped.length) return;
    const nearEnd = el.scrollWidth - el.clientWidth - el.scrollLeft < cardW * 6;
    const nearStart = el.scrollLeft < cardW * 6;
    if (nearEnd || nearStart) setVisibleCount(v => Math.min(v + ROW_PAGE_SIZE, capped.length));
  };

  const visibleItems = capped.slice(0, visibleCount);

  return (
    <div style={{ marginBottom: isDesktop ? 36 : 28, direction: "rtl" }}>
      {/* כותרת שורה */}
      <div style={{ padding: "0 16px", marginBottom: 12, display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          {isLiveRow && <Eye size={16} color="#e50914" />}
          <h2 style={{ fontSize: isDesktop ? 21 : 18, fontWeight: 900, color: "#fff", margin: 0, letterSpacing: "-0.3px" }}>{title}</h2>
          <span style={{ fontSize: 12, color: "#888" }}>({items.length})</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {/* "ראה הכל" בצד השני של החיצים: החיצים מזיזים בתוך השורה,
              וזה יוצא ממנה אל הקטגוריה כולה. */}
          {onSeeAll && (
            <button
              onClick={onSeeAll}
              style={{ background: "none", border: "none", color: "#bbb", cursor: "pointer", fontFamily: "inherit", fontSize: isDesktop ? 14 : 13, fontWeight: 700, padding: "6px 8px", marginLeft: 2, whiteSpace: "nowrap" }}
            >
              ראה הכל ›
            </button>
          )}
          <button onClick={() => scroll("right")} style={{ background: "rgba(255,255,255,0.055)", backdropFilter: "blur(14px) saturate(150%)", WebkitBackdropFilter: "blur(14px) saturate(150%)", border: "1px solid rgba(255,255,255,0.11)", color: "#fff", borderRadius: "50%", width: 32, height: 32, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, boxShadow: "0 2px 10px rgba(0,0,0,0.35)" }}>›</button>
          <button onClick={() => scroll("left")} style={{ background: "rgba(255,255,255,0.055)", backdropFilter: "blur(14px) saturate(150%)", WebkitBackdropFilter: "blur(14px) saturate(150%)", border: "1px solid rgba(255,255,255,0.11)", color: "#fff", borderRadius: "50%", width: 32, height: 32, cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, boxShadow: "0 2px 10px rgba(0,0,0,0.35)" }}>‹</button>
        </div>
      </div>
      {/* הcarousel */}
      <div ref={rowRef} onScroll={handleScroll} style={{ display: "flex", gap: 10, overflowX: "auto", scrollbarWidth: "none", msOverflowStyle: "none", padding: "4px 16px 8px", direction: "ltr" }}>
        {visibleItems.map((item) => {
          const isSer = !!item.episodes;
          const isLive = !!item.is_live;
          return (
            <NetflixCard
              key={isSer ? "s-" + item.name : item.id}
              item={item}
              isSer={isSer}
              isLive={isLive}
              onClick={handleItemClick}
              cardW={cardW}
              cardH={cardH}
            />
          );
        })}
        {/* אריח הסיום. מי שהגיע לקצה השורה בחיצים לא רואה את הכותרת יותר,
            ולכן "ראה הכל" שיושב רק שם היה מחייב אותו לגלול חזרה. */}
        {hasMore && (
          <button
            onClick={onSeeAll}
            style={{
              flexShrink: 0, width: cardW, height: cardH, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center",
              justifyContent: "center", gap: 10, borderRadius: 12,
              fontFamily: "inherit", color: "#fff",
              background: "rgba(255,255,255,0.055)",
              backdropFilter: "blur(14px) saturate(150%)",
              WebkitBackdropFilter: "blur(14px) saturate(150%)",
              border: "1px solid rgba(255,255,255,0.11)",
            }}
          >
            <span style={{
              width: 42, height: 42, borderRadius: "50%", fontSize: 22,
              display: "flex", alignItems: "center", justifyContent: "center",
              background: "rgba(255,255,255,0.08)",
              border: "1px solid rgba(255,255,255,0.14)",
            }}>›</span>
            <span style={{ fontSize: 13, fontWeight: 800 }}>ראה הכל</span>
            <span style={{ fontSize: 11, color: "#999" }}>{items.length} פריטים</span>
          </button>
        )}
      </div>
    </div>
  );
}


export { NetflixCard, NetflixRow, buildCardHref };
