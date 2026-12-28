// ─────────────────────────────────────────────────────────────────────────────
// מערכת העיצוב של ZOVEX לאתר — נגזרת ישירה מזו של האפליקציה.
//
// המקור: zovex-android/src/theme/tokens.js. הערכים זהים בכוונה, כי
// המטרה היא שהאתר והאפליקציה ייראו אותו מוצר. מה שהשתנה הוא רק
// הצורה: כאן זה CSS, שם React Native.
//
// הצבעים נחשפים גם כמשתני CSS על ‎:root‎ (ראו injectTokens), כדי
// שאפשר יהיה להשתמש בהם גם מתוך מחרוזות style ו-keyframes בלי לייבא.
//
// למה קובץ אחד ולא theme context: ZOVEX כהה בלבד, אין החלפת ערכת
// נושא בזמן ריצה, ולכן אובייקט קבוע הוא הזול והפשוט ביותר.
// ─────────────────────────────────────────────────────────────────────────────

export const colors = {
  // [v17] זהה לאפליקציה (zovex-android, ענף העיצוב החדש). הרקע חזר
  // לשחור־סגול עמוק: על הרקע הזה ה"אורורה" האדומה־סגולה־כחולה בראש
  // המסך נראית כמו אור, ובכחול־אפור היא נבלעה.
  bg: "#0A0A0C",
  surface: "#111216",
  surfaceElevated: "#17181C",
  primary: "#E01019",
  primaryHi: "#FF3A3C",
  text: "#F0F1F4",
  textSecondary: "#A9ACB6",
  textMuted: "#858893",
  border: "#2C2E35",
  auroraRed: "#C20A12",
  auroraViolet: "#3B0A0E",
  auroraBlue: "#27405F",
  success: "#3CBF8A",
  warning: "#F2B84B",

  overlay: "rgba(0,0,0,0.65)",
  scrim: "rgba(8,8,10,0.92)",
  focusTint: "rgba(224,16,25,0.18)",
  hairline: "rgba(255,255,255,0.10)",

  // "זכוכית": משטח כהה כמעט-אטום עם קו דק בהיר בקצה. באתר אפשר גם
  // backdrop-filter אמיתי, ולכן הוא נוסף — עם נפילה חזרה לרקע האטום
  // במנועים שאינם תומכים.
  glass: "rgba(24,25,30,0.94)",
  glassBorder: "rgba(255,255,255,0.12)",
  glassActive: "rgba(255,255,255,0.14)",
  glowRed: "rgba(224,16,25,0.55)",

  // ── צבעי הלוגו: כסף מוברש, אור אדום, ונגיעה של כחול קר ─────────────
  silver: "#C9CCD4",
  ink: "#0C0C0E",            // טקסט על כפתור כסוף
  playRed: "#D40C16",        // סמל אדום על כפתור כסוף
  coldBlue: "#69AEF0",
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, xxxl: 32 };
export const radius = { sm: 14, card: 20, button: 999, pill: 999, hero: 34 };

export const font = {
  hero: 32, screenTitle: 26, section: 19,
  cardTitle: 15, body: 14, label: 13, caption: 12,
  weightBold: 800, weightMed: 600,
};

export const motion = { fast: 120, base: 180, slow: 220, screen: 260 };
export const EASE = "cubic-bezier(0.22, 1, 0.36, 1)";

// ── עומק ────────────────────────────────────────────────────────────────
//
// מה שגורם למשטח להיראות צף ולא מודבק הוא שלוש שכבות ביחד, ולא צל
// אחד גדול:
//
//   1. קו פנימי בהיר בקצה העליון — "השתקפות" של אור מלמעלה. זה
//      הפרט שהכי מזוהה עם המראה של אפל, והוא גם הזול ביותר.
//   2. קו חיצוני דק שמפריד מהרקע.
//   3. צל רך ורחב עם היסט כלפי מטה, ולא טשטוש סימטרי.
//
// הצל כהה מאוד (0.55–0.8) כי הרקע עצמו כהה; צל חיוור על רקע כהה
// פשוט אינו נראה.
export const depth = (level = 2) => {
  const d = { 1: [10, 24, 0.5], 2: [16, 36, 0.6], 3: [24, 56, 0.72] }[level] || [16, 36, 0.6];
  const [y, blur, alpha] = d;
  return {
    boxShadow: [
      "inset 0 1px 0 rgba(255,255,255,0.07)",
      "0 0 0 1px rgba(255,255,255,0.07)",
      `0 ${y}px ${blur}px -${Math.round(blur / 3)}px rgba(0,0,0,${alpha})`,
    ].join(", "),
  };
};

// תנועה: עלייה קלה במגע/ריחוף. העקומה היא ease-out חד בהתחלה ורך
// בסוף — זה מה שגורם לתנועה להרגיש "חיה" ולא ליניארית.
export const lift = {
  transition: "transform 220ms cubic-bezier(0.22, 1, 0.36, 1), box-shadow 220ms ease",
};

// ── זכוכית אמיתית ───────────────────────────────────────────────────────
//
// ‎colors.glass‎ הוא ‎rgba(24,26,38,0.94)‎ — כמעט אטום. זה נכון
// *באפליקציה*: ב-React Native אין טשטוש רקע בלי ספרייה נייטיבית,
// ולכן "זכוכית" שם היא משטח כהה עם קו בהיר בקצה. בדפדפן יש
// ‎backdrop-filter‎ אמיתי, ורקע ב-94% אטימות פשוט מכסה אותו — מה
// שיוצא הוא פס שחור, לא זכוכית.
//
// לכן לאתר יש ערך משלו: רקע שקוף הרבה יותר, טשטוש חזק, והעלאת
// רוויה — הרוויה היא מה שגורם לצבעים שמתחת "לזלוג" דרך הזכוכית
// במקום להיראות אפורים, וזה הפרט שהכי מזוהה עם המראה הזה.
//
// שלוש שכבות בתוך ה-background: שיפוע לבן עדין מלמעלה למטה
// (האור), ומעליו גוון כהה — כך המשטח נראה כמו לוח זכוכית מואר
// מלמעלה ולא כמו מלבן צבוע.
// ── חומר: זכוכית ────────────────────────────────────────────────────────
//
// לפי skills/apple-design §12. הנוסחה שם היא רקע חצי־שקוף + טשטוש
// + העלאת רוויה + **קצה עליון בהיר** — "האור שנתפס בחומר". הקצה
// הבהיר הוא הפרט שהופך משטח שקוף למשהו שנראה כמו לוח ולא כמו חור.
//
// ‎colors.glass‎ של האפליקציה הוא 94% אטום, וזה נכון שם: ב-React
// Native אין טשטוש רקע בלי ספרייה נייטיבית. בדפדפן רקע כזה פשוט
// מכסה את ה-backdrop-filter, ומה שיוצא הוא פס שחור — בדיוק מה
// שנראה בסרגל התחתון. לכן לאתר יש חומר משלו.
//
// §12 גם קובע את ההיררכיה: משטח גדול נקרא עבה יותר — טשטוש חזק
// יותר וצל עמוק יותר מצ'יפ קטן. לכן ‎weight‎ ולא ערך אחד לכולם.
const MATERIAL = {
  chip:    { blur: 18, bg: 0.22, edge: 0.18, sat: 170 },
  panel:   { blur: 26, bg: 0.28, edge: 0.20, sat: 180 },
  chrome:  { blur: 36, bg: 0.34, edge: 0.24, sat: 190 },
};

export function glass(weight = "panel") {
  const m = MATERIAL[weight] || MATERIAL.panel;
  return {
    background:
      `linear-gradient(180deg, rgba(255,255,255,0.09) 0%, rgba(255,255,255,0.025) 48%, rgba(255,255,255,0.01) 100%), ` +
      `rgba(28,29,34,${m.bg})`,
    backdropFilter: `blur(${m.blur}px) saturate(${m.sat}%)`,
    WebkitBackdropFilter: `blur(${m.blur}px) saturate(${m.sat}%)`,
    border: `1px solid rgba(255,255,255,${m.edge * 0.6})`,
    borderTopColor: `rgba(255,255,255,${m.edge})`,
    boxShadow: `inset 0 1px 0 rgba(255,255,255,${m.edge})`,
  };
}

// זכוכית + צל, לשכבות שצפות מעל התוכן. §12: משטח גדול = צל עמוק יותר.
export function glassFloating(weight = "chrome", level = 3) {
  const g = glass(weight);
  return { ...g, boxShadow: `${g.boxShadow}, ${depth(level).boxShadow}` };
}

export const glassPanel = glass("panel");

// ── החתימה של העיצוב ────────────────────────────────────────────────────
//
// metal: הכפתור הראשי הוא מתכת מוברשת כמו ה-Z שבלוגו, והסמל שעליו אדום
//        כמו משולש הנגינה. אדום מלא שמור למצב "פעיל", להתקדמות ול-LIVE.
// flare: פס האור האדום שמתחת לשם בלוגו. מסמן את הלשונית הפעילה.
// rim:   קו המסגרת של האייקון — אדום בפינה אחת, כחול קר בשנייה.
export const metal = "linear-gradient(168deg,#FAFBFC 0%,#CDD0D7 38%,#A8ABB4 62%,#DFE1E6 100%)";
export const flare = "linear-gradient(90deg,transparent,#E01019 25%,#FF8A80 50%,#E01019 75%,transparent)";
export const rim = "linear-gradient(135deg,#F0242B 0%,#7D2226 13%,#4A4C54 32%,#2A2C32 66%,#3A5F8C 90%,#69AEF0 100%)";
export const FONT = "'Open Sans','Noto Sans Hebrew',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif";

export const btnMetal = {
  background: metal, color: colors.ink, border: "none", borderRadius: radius.pill,
  fontWeight: 800, cursor: "pointer", fontFamily: "inherit",
  boxShadow: "inset 0 1px 0 #fff, 0 10px 26px -12px rgba(224,16,25,0.55)",
};
export const btnGhost = {
  background: "rgba(22,23,27,0.78)", color: colors.text, borderRadius: radius.pill,
  border: `1px solid ${colors.glassBorder}`, fontWeight: 700, cursor: "pointer",
  fontFamily: "inherit",
};
export const roundBtn = {
  width: 46, height: 46, borderRadius: "50%", color: "#fff", cursor: "pointer",
  background: "rgba(18,19,23,0.78)", border: "1px solid rgba(255,255,255,0.14)",
  backdropFilter: "blur(14px)", WebkitBackdropFilter: "blur(14px)",
  display: "flex", alignItems: "center", justifyContent: "center",
};
export const chip = (on) => ({
  borderRadius: radius.pill, padding: "9px 18px", cursor: "pointer", fontFamily: "inherit",
  fontSize: 14, fontWeight: on ? 800 : 600, whiteSpace: "nowrap", flexShrink: 0,
  background: on ? metal : "rgba(26,27,32,0.9)", color: on ? colors.ink : colors.textSecondary,
  border: "1px solid " + (on ? "transparent" : "rgba(255,255,255,0.07)"),
});
// מסגרת בצבעי הלוגו לחלון צף, בלי אלמנט נוסף
export const rimmed = (bg = colors.surface) => ({
  background: `linear-gradient(${bg},${bg}) padding-box, ${rim} border-box`,
  border: "1.5px solid transparent",
});

// מזריק את הצבעים כמשתני CSS. נקרא פעם אחת מ-main/App.
export function injectTokens() {
  const r = document.documentElement;
  for (const [k, v] of Object.entries(colors)) r.style.setProperty(`--z-${k}`, v);
  for (const [k, v] of Object.entries(spacing)) r.style.setProperty(`--z-space-${k}`, `${v}px`);
  for (const [k, v] of Object.entries(radius)) r.style.setProperty(`--z-radius-${k}`, `${v}px`);
  r.style.setProperty("color-scheme", "dark");
}

export default { colors, spacing, radius, font, motion, depth, lift,
                 glass, glassFloating, glassPanel, injectTokens };
