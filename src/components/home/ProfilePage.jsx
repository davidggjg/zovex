import { colors, radius, rim, metal, flare } from "@/theme/tokens";
import { getLanguage, setLanguage } from "../../i18n";
import ZvIcon from "./ZvIcons";

// ─────────────────────────────────────────────────────────────────────────────
// דף החשבון. העתק של ProfilePanel מהאפליקציה: מסך שלם ולא חלון צף.
//
// המבנה זהה: כרטיס עליון עם התמונה, השם והאימייל, ואחריו קבוצות של שורות
// על משטח surfaceElevated ברדיוס 14, עם כותרת קטנה ואפורה מעל כל קבוצה:
// "הצפייה שלי", "האפליקציה", "חשבון". פעולות הסיכון (יציאה) יושבות
// בקבוצה נפרדת בסוף, באדום, כדי שלא יילחצו בטעות.
//
// לכל שורה יש סמל מ-ZvIcons, באותו קו כמו תפריט הצד.
//
// כל שורה היא ‎<button>‎ או ‎<a>‎ אמיתי, כך שהשלט בטלוויזיה מנווט ביניהן
// בחצים כמו בכל מקום אחר.
// ─────────────────────────────────────────────────────────────────────────────
const BASE = import.meta.env.BASE_URL;
const TELEGRAM_GROUP = "https://t.me/ZOVE8";
const DISCORD_INVITE = "https://discord.gg/z3qaFywJk";

function Row({ icon, label, hint, onClick, href, external, danger, last, value }) {
  const inner = (
    <>
      <span className="zv-prow__icon" style={{ color: danger ? colors.primaryHi : colors.textSecondary,
             background: danger ? "rgba(224,16,25,0.14)" : "rgba(255,255,255,0.06)" }}>
        <ZvIcon name={icon} size={20} />
      </span>
      <span style={{ flex: 1, minWidth: 0, textAlign: "right" }}>
        <span style={{ display: "block", fontSize: 15.5, fontWeight: 700,
                       color: danger ? colors.primaryHi : colors.text }}>{label}</span>
        {!!hint && <span style={{ display: "block", fontSize: 12, color: colors.textMuted, marginTop: 2 }}>{hint}</span>}
      </span>
      {value && <span style={{ fontSize: 13, color: colors.textMuted, fontWeight: 600 }}>{value}</span>}
      <span aria-hidden="true" style={{ color: colors.textMuted, fontSize: 20, lineHeight: 1, marginInlineStart: 4 }}>‹</span>
    </>
  );
  const style = { borderBottom: last ? "none" : `1px solid ${colors.border}` };
  return href
    ? <a className="zv-prow" href={href} style={style}
         {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}>{inner}</a>
    : <button type="button" className="zv-prow" onClick={onClick} style={style}>{inner}</button>;
}

const Head = ({ children }) => (
  <div style={{ color: colors.text, fontSize: 16, fontWeight: 800, textAlign: "right", margin: "24px 6px 11px" }}>{children}</div>
);

const Section = ({ title, children }) => (
  <>
    <Head>{title}</Head>
    <div style={{ background: colors.surface, borderRadius: 26, overflow: "hidden",
                  border: `1px solid ${colors.glassBorder}` }}>{children}</div>
  </>
);

/** ריבוע גדול לדברים שנכנסים אליהם הכי הרבה. */
const Tile = ({ icon, label, hint, onClick }) => (
  <button type="button" className="zv-tile" onClick={onClick}>
    <span><ZvIcon name={icon} size={24} /></span>
    <b>{label}</b>
    {!!hint && <small>{hint}</small>}
  </button>
);

export default function ProfilePage({ user, historyCount = 0, onClearHistory, onPick, onSupport,
                                      loginWithGoogle, onLogout, onClose }) {
  const he = getLanguage() === "he";
  const name = user?.name || user?.given_name || "אורח";
  const letter = (user?.given_name || user?.name || "Z")[0];

  return (
    <div dir="rtl" style={{ position: "relative", zIndex: 2, maxWidth: 720, margin: "0 auto",
                            padding: "6px 16px 24px", animation: "zvPageIn 260ms cubic-bezier(0.22,1,0.36,1)" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between",
                    margin: "4px 2px 14px" }}>
        <h2 style={{ margin: 0, fontSize: 28, fontWeight: 800, color: colors.text }}>פרופיל</h2>
        <button type="button" onClick={onClose} aria-label="חזרה לדף הבית" className="zv-prow__back">
          <ZvIcon name="home" size={20} />
        </button>
      </div>

      {/* כרטיס עליון */}
      <div style={{ background: colors.surfaceElevated, borderRadius: 26, overflow: "hidden",
                    border: `1px solid ${colors.glassBorder}`, position: "relative" }}>
        <div aria-hidden="true" style={{ position: "absolute", top: 0, left: "30%", right: "30%", height: 3, background: flare }} />
        <div aria-hidden="true" style={{ position: "absolute", inset: 0, pointerEvents: "none",
          background: "radial-gradient(120% 120% at 50% -10%, rgba(194,10,18,0.42) 0%, rgba(194,10,18,0.1) 48%, rgba(0,0,0,0) 75%)" }} />
        <div style={{ position: "relative", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12, padding: "26px 18px 20px" }}>
          {user?.picture ? (
            <img src={user.picture} alt="" style={{ width: 92, height: 92, borderRadius: 46, flexShrink: 0, padding: 3, objectFit: "cover", background: rim }}
                 onError={e => { e.target.style.display = "none"; }} />
          ) : (
            <span style={{ width: 92, height: 92, borderRadius: 46, flexShrink: 0,
                           background: `linear-gradient(#24262C,#24262C) padding-box, ${rim} border-box`, border: "3px solid transparent",
                           display: "flex", alignItems: "center", justifyContent: "center",
                           color: "#fff", fontSize: 38, fontWeight: 800 }}>
              {user ? letter : <ZvIcon name="user" size={42} strokeWidth={1.7} />}
            </span>
          )}
          <div style={{ minWidth: 0, maxWidth: "100%" }}>
            <div style={{ fontSize: 24, fontWeight: 800, color: colors.text, overflow: "hidden",
                          textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{name}</div>
            <div style={{ fontSize: 13, color: colors.textMuted, marginTop: 3, lineHeight: 1.45,
                          overflowWrap: "anywhere" }}>
              {user?.email || (he ? "התחבר כדי לשמור מועדפים והיסטוריה בכל המכשירים" : "Sign in to sync favorites and history")}
            </div>
          </div>
        </div>
        {!user && (
          <div style={{ position: "relative", padding: "0 18px 18px" }}>
            <button type="button" onClick={loginWithGoogle} className="zv-prow__google">
              <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
                <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/>
                <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/>
                <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/>
                <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/>
              </svg>
              {he ? "התחבר עם Google" : "Sign in with Google"}
            </button>
          </div>
        )}
      </div>

      <Head>{he ? "הצפייה שלי" : "My viewing"}</Head>
      <div className="zv-tiles">
        <Tile icon="history" label={he ? "היסטוריית צפייה" : "Watch history"}
              hint={historyCount ? (he ? `${historyCount} פריטים` : `${historyCount} items`) : null}
              onClick={() => onPick("היסטוריה")} />
        <Tile icon="heart" label={he ? "המועדפים שלי" : "My favorites"}
              hint={he ? "מסונכרן עם האפליקציה" : "Synced with the app"}
              onClick={() => onPick("מועדפים")} />
      </div>

      <Section title={he ? "האפליקציה" : "App"}>
        <Row icon="globe" label={he ? "שפה" : "Language"} value={he ? "עברית" : "English"}
             onClick={() => setLanguage(he ? "en" : "he")} />
        <Row icon="phone" label={he ? "הורדת האפליקציה" : "Get the app"}
             hint={he ? "לטלפון, לטאבלט ול-Android TV" : "Phone, tablet and Android TV"} href={`${BASE}app/`} />
        <Row icon="support" label={he ? "תמיכה וביקורות" : "Support & reviews"}
             hint={he ? "דעות המשתמשים, דירוג ודיווח תקלות" : "Reviews, ratings and bug reports"} onClick={onSupport} />
        <Row icon="gift" label={he ? "ZOVEX חינמי לגמרי" : "ZOVEX is completely free"}
             hint={he ? "מישהו גבה ממך כסף? זה לא אנחנו, כתוב לנו" : "Someone charged you? Tell us"} onClick={onSupport} />
        <Row icon="send" label={he ? "קבוצת הטלגרם" : "Telegram group"} href={TELEGRAM_GROUP} external />
        <Row icon="community" label={he ? "שרת הדיסקורד" : "Discord server"} href={DISCORD_INVITE} external last />
      </Section>

      <Section title={he ? "מידע ותנאים" : "Info & terms"}>
        <Row icon="lock" label={he ? "מדיניות פרטיות" : "Privacy policy"}
             hint={he ? "איזה מידע נשמר ומה נעשה בו" : "What is stored and why"} href={`${BASE}privacy/`} />
        <Row icon="doc" label={he ? "תנאי שימוש" : "Terms of use"} href={`${BASE}legal?doc=terms`} />
        <Row icon="copyright" label={he ? "זכויות יוצרים והסרת תוכן" : "Copyright & takedown"} href={`${BASE}legal?doc=copyright`} />
        <Row icon="info" label={he ? "אודות" : "About"} href={`${BASE}legal?doc=about`} last />
      </Section>

      <Section title={he ? "חשבון" : "Account"}>
        {!!user && historyCount > 0 && (
          <Row icon="trash" danger label={he ? "נקה היסטוריית צפייה" : "Clear watch history"} onClick={onClearHistory} />
        )}
        <Row icon="logout" danger last
             label={user ? (he ? "יציאה מהחשבון" : "Sign out") : (he ? "יציאה ממצב אורח" : "Leave guest mode")}
             onClick={onLogout} />
      </Section>
    </div>
  );
}

export const PROFILE_CSS = `
.zv-row__clear{all:unset;box-sizing:border-box;display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:0 14px;cursor:pointer;
  border-radius:${radius.pill}px;font-size:13.5px;font-weight:700;white-space:nowrap;color:${colors.primaryHi};background:rgba(224,16,25,0.14)}
.zv-row__clear:hover{background:rgba(224,16,25,0.26)}
.zv-row__clear:focus-visible,html[data-tv] .zv-row__clear:focus{outline:3px solid #fff}
.zv-cardx{position:relative;flex-shrink:0}
/* שטח לחיצה של 44, עיגול נראה של 28 */
.zv-cardx__rm{all:unset;box-sizing:border-box;position:absolute;top:0;left:0;width:44px;height:44px;cursor:pointer;z-index:2;
  display:flex;align-items:center;justify-content:center;-webkit-tap-highlight-color:transparent}
.zv-cardx__rm i{width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;
  font-style:normal;font-size:12px;font-weight:700;color:#fff;background:rgba(8,8,10,0.78);border:1px solid rgba(255,255,255,0.28)}
.zv-cardx__rm:hover i,.zv-cardx__rm:active i{background:${colors.primary}}
.zv-cardx__rm:focus-visible i{outline:3px solid #fff}
/* בשלט ה-✕ היה עצירה מיותרת בין כל שני כרטיסים. שם יש "נקה הכול" */
html[data-tv] .zv-cardx__rm{display:none}
@keyframes zvPageIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
.zv-prow{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:12px;width:100%;
  padding:13px 18px;cursor:pointer;text-decoration:none;transition:background-color 120ms ease}
.zv-prow:hover,.zv-prow:focus-visible{background:rgba(255,255,255,0.06)}
.zv-prow__icon{width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;flex-shrink:0}
.zv-prow__back{all:unset;box-sizing:border-box;width:46px;height:46px;border-radius:50%;cursor:pointer;
  display:flex;align-items:center;justify-content:center;color:${colors.text};
  background:${colors.glass};border:1px solid ${colors.glassBorder}}
.zv-prow__google{all:unset;box-sizing:border-box;width:100%;display:flex;align-items:center;justify-content:center;gap:10px;
  padding:14px 18px;border-radius:${radius.button}px;background:${metal};color:#0C0C0E;font-size:15.5px;font-weight:800;cursor:pointer}
.zv-prow__google:hover{filter:brightness(1.05)}
html[data-tv] .zv-prow:focus{outline:none!important;transform:none!important;background:rgba(255,255,255,0.14);
  box-shadow:inset 0 0 0 3px #fff}
html[data-tv] .zv-prow__google:focus,html[data-tv] .zv-prow__back:focus{outline:4px solid #fff;outline-offset:3px;transform:none!important}
`;
