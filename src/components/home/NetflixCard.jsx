import { colors, radius, depth, lift } from "@/theme/tokens";
import React from "react";
import ZvIcon from "./ZvIcons";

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

// ── הכרטיס: העתק של NetflixCard מהאפליקציה ──────────────────────────────
//
// תמונה ברדיוס 12 על surfaceElevated, ומתחתיה גוש טקסט בגובה **קבוע**:
// שם בשתי שורות (15/19, מודגש) ושורת meta קטנה ("סרט · 2009"). הגובה
// קבוע כדי ששם בשורה אחת ושם בשתיים לא ייתנו כרטיסים בגבהים שונים באותה
// שורה. זה מה שגרם באפליקציה לשורה "לקפוץ".
//
// על הפוסטר עצמו אין תג "סדרה". הסוג כתוב בשורת ה-meta, כמו שם. LIVE
// נשאר על התמונה, כי הוא מצב ולא סוג.
const TITLE_LH = 19, TITLE_H = 5 + TITLE_LH * 2, META_H = 16;

function metaOf(item, isSer, isLive) {
  if (isLive) return "שידור חי";
  const kind = isSer ? "סדרה" : "סרט";
  const year = item.year || (item.episodes && item.episodes[0] && item.episodes[0].year);
  return year ? `${kind} · ${year}` : kind;
}

function NetflixCard({ item, isSer, isLive, onClick, cardW, cardH }) {
  // פרק בודד (המשך צפייה, היסטוריה): השם הוא שם הסדרה, והפרק עצמו
  // ("ע׳2 פ׳5") יושב בתג על התמונה, כמו epBadge באפליקציה.
  const title = isSer ? item.name : (item.series_name || item.title);
  const epLabel = item._label ? item._label.split(" · ").slice(1).join(" · ") : "";
  const href = buildCardHref(item, isSer, isLive);
  const pos = Number(item.position) || 0, dur = Number(item.duration) || 0;
  const resume = !isLive && pos > 0 && dur > 0 && pos < dur
    ? { pct: Math.max(2, Math.min(100, (pos / dur) * 100)), left: dur - pos } : null;
  const rate = Number(item.rating || item.vote_average || 0);
  return (
    <a
      href={href}
      className="zv-card"
      onClick={e => { e.preventDefault(); onClick(item, isSer); }}
      style={{ flexShrink: 0, width: cardW, cursor: "pointer", direction: "rtl" }}
    >
      <div className={"zv-card__art" + (isLive ? " is-live" : "")}
           style={{ width: "100%", height: cardH, aspectRatio: cardH ? undefined : "1 / 1.48",
                    background: colors.surfaceElevated,
                    borderRadius: radius.card }}>
        {item.thumbnail_url ? (
          <img src={item.thumbnail_url} alt={title} loading="lazy" decoding="async"
               style={{ width: "100%", height: "100%", display: "block",
                        objectFit: isLive ? "contain" : "cover", padding: isLive ? 14 : 0 }}
               onError={e => e.target.style.display = "none"} />
        ) : (
          <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center",
                        justifyContent: "center", fontSize: 28 }}>{isLive ? "📡" : "🎬"}</div>
        )}
        {isLive && (
          <div style={{ position: "absolute", top: 8, right: 8, background: colors.primary,
                        border: `1px solid ${colors.primaryHi}`, borderRadius: radius.pill,
                        padding: "3px 9px", fontSize: 10.5, color: "#fff", fontWeight: 800,
                        display: "flex", alignItems: "center", gap: 4, lineHeight: 1.2 }}>
            <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#fff",
                           display: "inline-block", animation: "livePulseDot 1.4s ease-in-out infinite" }} />
            LIVE
          </div>
        )}
        {epLabel && (
          <div style={{ position: "absolute", bottom: 9, right: 9, maxWidth: "calc(100% - 18px)", textAlign: "center",
                        background: "rgba(8,8,10,0.84)", borderRadius: radius.pill, padding: "3px 10px",
                        fontSize: 11, color: "#fff", fontWeight: 800, overflow: "hidden",
                        textOverflow: "ellipsis", whiteSpace: "nowrap",
                        marginBottom: resume ? 11 : 0 }}>
            {epLabel}
          </div>
        )}
        {resume && (
          <div style={{ position: "absolute", left: 12, right: 12, bottom: 9, height: 4,
                        borderRadius: 9, overflow: "hidden", background: "rgba(255,255,255,0.3)" }}>
            <div style={{ height: "100%", width: `${resume.pct}%`, background: colors.primary, borderRadius: 9 }} />
          </div>
        )}
      </div>
      <div style={{ height: TITLE_H + META_H, overflow: "hidden" }}>
        <div className="zv-card__title" style={{ height: TITLE_H, paddingTop: 5, paddingInline: 2,
                      fontSize: 15, lineHeight: `${TITLE_LH}px`, fontWeight: 700,
                      color: colors.text, textAlign: "right", overflow: "hidden",
                      display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}>
          {title}
        </div>
        <div style={{ height: META_H, display: "flex", alignItems: "center", gap: 6,
                      paddingInline: 2, direction: "rtl" }}>
          <span style={{ color: colors.textMuted, fontSize: 11.5, fontWeight: 600,
                         whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
            {metaOf(item, isSer, isLive)}
          </span>
          {rate > 0 && <span style={{ color: colors.text, fontSize: 11.5, fontWeight: 800 }}><span style={{ color: colors.primaryHi }}>★</span> {rate.toFixed(1)}</span>}
        </div>
      </div>
    </a>
  );
}

// רוחב כרטיס כמו באפליקציה: שלוש עמודות בטלפון, ‎(SW − 16 − 3·10) / 3‎,
// גובה ‎1.48 × רוחב‎. במחשב ובטלוויזיה רוחב קבוע.
export function useCardSize(isDesktop) {
  const [vw, setVw] = React.useState(() => { try { return window.innerWidth; } catch { return 390; } });
  React.useEffect(() => {
    const f = () => setVw(window.innerWidth);
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  const tv = typeof document !== "undefined" && document.documentElement.hasAttribute("data-tv");
  const w = tv ? 210 : isDesktop ? 176 : Math.max(96, Math.floor((Math.min(vw, 760) - 16 - 30) / 3));
  return { cardW: w, cardH: Math.floor(w * 1.48), vw };
}

const ROW_PAGE_SIZE = 20;

// תקרה לשורה במסך הבית. בלעדיה שורה אחת יכולה להימשך למאות פריטים, ומסך
// הבית הופך לכל הקטלוג בבת אחת — בדיוק העומס שאין שום סיבה להגיש למי
// שעוד לא בחר קטגוריה. שלושים זה בערך עשר "דפיקות" של חץ, מספיק כדי
// להתרשם ולא מספיק כדי להיתקע.
//
// התקרה חלה רק כשיש ‎onSeeAll‎, כלומר רק כשיש לאן להמשיך. בלי יעד היא
// הייתה פשוט מסתירה תוכן בלי דרך להגיע אליו.
const ROW_MAX = 30;

function NetflixRow({ title, items, isDesktop, handleItemClick, isLiveRow, onSeeAll, onRemove, onClear }) {
  const rowRef = React.useRef(null);
  // ערוץ חי אינו פוסטר. הלוגו שלו ריבועי או רוחבי, ומלבן 2:3 עם
  // objectFit: cover חתך אותו — זה מה שנראה כמו "מפוצל לחצי, לא רואים
  // כלום". אריח 16:9 מתאים לצורת הלוגו, ושאר הכרטיסים גדלו מעט.
  const { cardW, cardH } = useCardSize(isDesktop);
  const [visibleCount, setVisibleCount] = React.useState(ROW_PAGE_SIZE);

  // הרשימה עצמה משתנה (חיפוש/קטגוריה) - איפוס לדף הראשון בכל פעם שהתוכן משתנה
  React.useEffect(() => { setVisibleCount(ROW_PAGE_SIZE); }, [items]);

  const scroll = (dir) => {
    if (!rowRef.current) return;
    const amount = cardW * 3 + 30;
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
    <div style={{ marginBottom: isDesktop ? 30 : 22, direction: "rtl" }}>
      {/* כותרת שורה כמו rowHeader באפליקציה: 20px, 800, צמודה לימין,
          בלי ספירה. נקודת LIVE פועמת לפני שורות שידור חי. החיצים ו"ראה
          הכל" הם תוספת של האתר: במחשב אין החלקה באצבע. */}
      <div style={{ padding: "0 14px", marginBottom: 10, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
          {isLiveRow && <span style={{ width: 9, height: 9, borderRadius: "50%", background: colors.primary, flexShrink: 0, animation: "livePulseDot 1.4s ease-in-out infinite" }} />}
          <h2 className="zv-row__title" style={{ fontSize: isDesktop ? 22 : 20, fontWeight: 700, color: colors.text, margin: 0, letterSpacing: "-0.01em", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{title}</h2>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
          {onClear && (
            <button type="button" onClick={onClear} className="zv-row__clear"><ZvIcon name="trash" size={16} /> נקה הכול</button>
          )}
          {onSeeAll && (
            <button onClick={onSeeAll} className="zv-row__all"
              style={{ background: "none", border: "none", color: colors.textSecondary, cursor: "pointer", fontFamily: "inherit", fontSize: 13, fontWeight: 700, padding: "6px 6px", whiteSpace: "nowrap" }}>
              הכל ›
            </button>
          )}
          {isDesktop && <>
            <button onClick={() => scroll("right")} aria-label="הקודם" className="zv-row__arrow">›</button>
            <button onClick={() => scroll("left")} aria-label="הבא" className="zv-row__arrow">‹</button>
          </>}
        </div>
      </div>
      {/* הcarousel */}
      <div ref={rowRef} onScroll={handleScroll} className="zv-row__list" style={{ display: "flex", gap: 10, overflowX: "auto", scrollbarWidth: "none", msOverflowStyle: "none", padding: "4px 13px 10px", direction: "ltr", scrollSnapType: "x proximity", overscrollBehaviorX: "contain" }}>
        {visibleItems.map((item) => {
          const isSer = !!item.episodes;
          const isLive = !!item.is_live;
          const key = isSer ? "s-" + item.name : item.id;
          const card = (
            <NetflixCard
              key={key}
              item={item}
              isSer={isSer}
              isLive={isLive}
              onClick={handleItemClick}
              cardW={cardW}
              cardH={cardH}
            />
          );
          // כפתור ההסרה הוא אח של הקישור ולא בתוכו: כפתור בתוך ‎<a>‎ אינו תקין
          if (!onRemove) return card;
          return (
            <div key={key} className="zv-cardx">
              {card}
              <button type="button" className="zv-cardx__rm" onClick={() => onRemove(item)}
                      title="הסרה מהרשימה" aria-label={`הסרת ${item.series_name || item.title || "הפריט"} מהרשימה`}><i>✕</i></button>
            </div>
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
              justifyContent: "center", gap: 10, borderRadius: radius.card,
              fontFamily: "inherit", color: "#fff",
              background: colors.glass,
              border: `1px solid ${colors.glassBorder}`,
            }}
          >
            <span style={{
              width: 42, height: 42, borderRadius: "50%", fontSize: 22,
              display: "flex", alignItems: "center", justifyContent: "center",
              background: "rgba(255,255,255,0.08)",
              border: "1px solid rgba(255,255,255,0.14)",
            }}>›</span>
            <span style={{ fontSize: 13, fontWeight: 800 }}>ראה הכל</span>
            <span style={{ fontSize: 12, color: colors.textSecondary }}>{items.length} פריטים</span>
          </button>
        )}
      </div>
    </div>
  );
}


export { NetflixCard, NetflixRow, buildCardHref };
