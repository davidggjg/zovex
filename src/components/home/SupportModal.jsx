import { useState, useEffect, useRef, useCallback } from "react";
import { X, Send as SendIcon } from "lucide-react";
import { colors, radius, chip, metal, btnMetal, rimmed } from "@/theme/tokens";
import AuroraBackdrop from "./AuroraBackdrop";

// ─────────────────────────────────────────────────────────────────────────────
// צ'אט תמיכה באתר. עד עכשיו כפתור התמיכה הוביל לטלגרם, ושם אין דרך לדעת מי
// כתב: אין אימייל, אין חשבון, ואי אפשר לחסום מישהו שכותב דברים פוגעניים.
// כאן ההודעה נשלחת עם המזהה "g:<email>" — אותו פורמט שהאפליקציה שולחת, כך
// ששני הערוצים מגיעים לאותו שרשור בדשבורד — ולכן לכל הודעה יש כתובת שאפשר
// לחסום.
//
// לכן גם רק מחוברים יכולים לכתוב: בלי אימייל אין מה לחסום, וזו כל הנקודה.
// מי שאינו מחובר מקבל הסבר וקישור לקבוצת הטלגרם, שהיא ערוץ נפרד שבו יש
// שליטה משלה — ולא נכנס לתיבת התמיכה.
// ─────────────────────────────────────────────────────────────────────────────

const KINDS = [
  { k: "support", label: "תמיכה" },
  { k: "review", label: "חוות דעת" },
  { k: "tip", label: "טיפ" },
];

const TELEGRAM_GROUP = "https://t.me/ZOVE8";
const DISCORD_INVITE = "https://discord.gg/z3qaFywJk";

// נקודות הקצה יושבות על אותו דומיין שממנו מוגש האתר, ולכן נתיב יחסי —
// בלי CORS ובלי תלות בכתובת חיצונית שעלולה להתיישן.
async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}

export default function SupportModal({ open, onClose, user, loginWithGoogle, page = false }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [kind, setKind] = useState("support");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);

  const userId = user?.email ? "g:" + user.email : null;

  const load = useCallback(async () => {
    if (!userId) { setLoading(false); return; }
    try {
      const d = await api(`/feedback/mine?user_id=${encodeURIComponent(userId)}`);
      setMessages(Array.isArray(d.messages) ? d.messages : []);
    } catch {
      setError("לא ניתן לטעון את השיחה כרגע");
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => { if (open) { setLoading(true); setError(""); load(); } }, [open, load]);

  // רענון בזמן שהחלון פתוח, כדי שתשובה מהמנהל תופיע בלי לרענן את הדף
  useEffect(() => {
    if (!open || !userId) return;
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [open, userId, load]);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages.length]);

  const send = async () => {
    const body = text.trim();
    if (!body || !userId || sending) return;
    setSending(true);
    setError("");
    // מוסיפים מיד לתצוגה כדי שההודעה לא "תיעלם" בזמן ההמתנה לשרת
    const optimistic = { from: "user", text: body, ts: new Date().toISOString(), kind };
    setMessages(m => [...m, optimistic]);
    setText("");
    try {
      await api("/feedback/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: userId, name: user.name || "", email: user.email,
          text: body, kind,
        }),
      });
      load();
    } catch {
      setError("השליחה נכשלה. נסה שוב.");
      setMessages(m => m.filter(x => x !== optimistic));
      setText(body);
    } finally {
      setSending(false);
    }
  };

  // Escape סוגר, והגלילה של הדף שמאחור ננעלת בזמן שהחלון פתוח
  useEffect(() => {
    if (!open || page) return;      // כלשונית זה דף רגיל, אין מה לנעול
    const onKey = e => { if (e.key === "Escape") onClose(); };
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = prev; };
  }, [open, onClose, page]);

  if (!open && !page) return null;

  return (
    <div
      onClick={page ? undefined : onClose}
      {...(page ? { "aria-label": "תמיכה" } : { role: "dialog", "aria-modal": "true", "aria-label": "תמיכה" })}
      style={page ? {
        // לשונית בטלפון: דף מלא מעל הסרגל התחתון
        position: "relative", isolation: "isolate", direction: "rtl",
        height: "100dvh", paddingBottom: "calc(74px + env(safe-area-inset-bottom, 0px))", boxSizing: "border-box",
      } : {
        // חלון ממורכז ולא גיליון שעולה מלמטה: נראה מקצועי, ובטלפון
        // משאיר שוליים כדי שיהיה ברור שזה חלון מעל האתר.
        position: "fixed", inset: 0, zIndex: 1200, direction: "rtl",
        background: "rgba(5,5,6,0.78)", backdropFilter: "blur(8px)",
        WebkitBackdropFilter: "blur(8px)",
        display: "flex", alignItems: "center", justifyContent: "center",
        padding: "max(16px, env(safe-area-inset-top)) 16px max(16px, env(safe-area-inset-bottom))",
        animation: "zvSupFade 180ms ease-out",
      }}
    >
      <style>{`@keyframes zvSupFade{from{opacity:0}to{opacity:1}}
        @keyframes zvSupPop{from{opacity:0;transform:translateY(8px) scale(.97)}to{opacity:1;transform:none}}
        @media (prefers-reduced-motion: reduce){.zv-sup-card{animation:none!important}}`}</style>
      {page && <AuroraBackdrop height={300} />}
      <div
        className={page ? undefined : "zv-sup-card"}
        onClick={e => e.stopPropagation()}
        style={page ? {
          position: "relative", zIndex: 1, height: "100%", display: "flex", flexDirection: "column", overflow: "hidden",
        } : {
          width: "100%", maxWidth: 540, height: "min(80vh, 660px)",
          animation: "zvSupPop 220ms cubic-bezier(.2,.8,.2,1)",
          ...rimmed(colors.surface), borderRadius: 34,
          display: "flex", flexDirection: "column", overflow: "hidden",
          boxShadow: "0 30px 80px -10px #000",
        }}
      >
        <div style={{
          display: "flex", alignItems: "center", justifyContent: "space-between",
          padding: page ? "18px 18px 10px" : "18px 20px 12px",
        }}>
          <div style={{ color: colors.text, fontSize: page ? 28 : 24, fontWeight: 800 }}>תמיכה</div>
          <button onClick={onClose} aria-label="סגור" style={{
            background: colors.glass, border: `1px solid ${colors.glassBorder}`,
            borderRadius: "50%", width: 44, height: 44, cursor: "pointer",
            display: "flex", alignItems: "center", justifyContent: "center",
          }}>
            <X size={18} color="#fff" />
          </button>
        </div>

        {!userId ? (
          <div style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: "30px 26px", textAlign: "center", gap: 14 }}>
            <img src={`${import.meta.env.BASE_URL}zovex-icon.png`} alt="" width="96" height="96" />
            <div style={{ color: "#fff", fontSize: 18, fontWeight: 800 }}>אנא התחברו עם Google כדי לכתוב לתמיכה</div>
            <div style={{ color: colors.textSecondary, fontSize: 13, lineHeight: 1.6, maxWidth: 330 }}>
              ההתחברות מאפשרת לנו לענות לכם אישית ולעקוב אחרי הפנייה.
            </div>
            {loginWithGoogle && (
              <button onClick={loginWithGoogle} style={{
                ...btnMetal, marginTop: 4, padding: "14px 28px", fontSize: 15,
                display: "flex", alignItems: "center", gap: 10,
              }}>
                <svg width="18" height="18" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.2l6.7-6.7C35.7 2.4 30.2 0 24 0 14.8 0 6.9 5.4 2.8 13.3l7.8 6.1C12.5 13 17.8 9.5 24 9.5z"/><path fill="#4285F4" d="M46.6 24.5c0-1.6-.1-3.1-.4-4.5H24v8.5h12.7c-.5 2.9-2.2 5.3-4.7 6.9l7.3 5.7c4.3-4 6.3-9.9 7.3-16.6z"/><path fill="#FBBC05" d="M10.6 28.6A14.7 14.7 0 0 1 9.5 24c0-1.6.3-3.2.8-4.6L2.5 13.3A23.8 23.8 0 0 0 0 24c0 3.8.9 7.4 2.5 10.6l8.1-6z"/><path fill="#34A853" d="M24 48c6.2 0 11.4-2 15.2-5.5l-7.3-5.7c-2 1.4-4.6 2.2-7.9 2.2-6.2 0-11.5-4.2-13.4-9.9l-7.9 6.1C6.9 42.6 14.8 48 24 48z"/><path fill="none" d="M0 0h48v48H0z"/></svg>
                התחבר עם Google
              </button>
            )}
            <div style={{
              marginTop: loginWithGoogle ? 0 : 6, display: "flex", gap: 14,
              alignItems: "center", justifyContent: "center",
            }}>
              <a href={TELEGRAM_GROUP} target="_blank" rel="noreferrer" style={{
                color: colors.silver, fontSize: 13, textDecoration: "none",
              }}>
                קבוצת הטלגרם ←
              </a>
              <a href={DISCORD_INVITE} target="_blank" rel="noreferrer" style={{
                color: colors.silver, fontSize: 13, textDecoration: "none",
              }}>
                שרת הדיסקורד ←
              </a>
            </div>
          </div>
        ) : (
          <>
            <div style={{ flex: 1, overflowY: "auto", padding: "10px 18px 6px" }}>
              {loading ? (
                <div style={{ color: colors.textMuted, textAlign: "center", padding: 30, fontSize: 13 }}>טוען…</div>
              ) : messages.length === 0 ? (
                <div style={{ color: colors.textSecondary, textAlign: "center", padding: "34px 20px", fontSize: 13, lineHeight: 1.7 }}>
                  אין עדיין הודעות.<br />כתבו לנו — בעיה, בקשה לסרט, או סתם חוות דעת.
                </div>
              ) : (
                messages.map((m, i) => {
                  const mine = m.from === "user";
                  return (
                    <div key={i} style={{ display: "flex", justifyContent: mine ? "flex-start" : "flex-end", marginBottom: 9 }}>
                      <div style={{
                        maxWidth: "80%", padding: "11px 17px",
                        borderRadius: mine ? "24px 8px 24px 24px" : "24px 24px 24px 8px",
                        background: mine ? "#8A0E15" : "rgba(30,31,37,0.95)",
                        border: "1px solid " + (mine ? "transparent" : "rgba(255,255,255,0.08)"),
                        color: mine ? "#fff" : colors.text,
                        fontSize: 14, lineHeight: 1.5, whiteSpace: "pre-wrap", wordBreak: "break-word",
                      }}>
                        {m.text}
                      </div>
                    </div>
                  );
                })
              )}
              <div ref={endRef} />
            </div>

            {!!error && (
              <div style={{ color: colors.primaryHi, fontSize: 12, padding: "0 16px 6px" }}>{error}</div>
            )}

            <div style={{ padding: "10px 18px 16px" }}>
              <div style={{ display: "flex", gap: 12, marginBottom: 9, fontSize: 11.5 }}>
                <a href={TELEGRAM_GROUP} target="_blank" rel="noreferrer" style={{ color: colors.silver, textDecoration: "none" }}>
                  קהילת הטלגרם ←
                </a>
                <a href={DISCORD_INVITE} target="_blank" rel="noreferrer" style={{ color: colors.silver, textDecoration: "none" }}>
                  קהילת הדיסקורד ←
                </a>
              </div>
              <div style={{ display: "flex", gap: 7, marginBottom: 9 }}>
                {KINDS.map(k => (
                  <button key={k.k} onClick={() => setKind(k.k)} style={{ ...chip(kind === k.k), padding: "8px 14px", fontSize: 13 }}>{k.label}</button>
                ))}
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
                <textarea className="zv-in"
                  value={text}
                  onChange={e => setText(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
                  placeholder="כתבו הודעה…"
                  rows={1}
                  style={{
                    flex: 1, resize: "none", borderRadius: 26, padding: "13px 18px",
                    background: colors.surfaceElevated, border: `1px solid ${colors.glassBorder}`,
                    color: "#fff", fontSize: 15, fontFamily: "inherit", outline: "none", lineHeight: 1.45,
                  }}
                />
                <button
                  onClick={send}
                  disabled={sending || !text.trim()}
                  aria-label="שלח"
                  style={{
                    width: 50, height: 50, borderRadius: "50%", flexShrink: 0, border: "none",
                    background: text.trim() ? metal : "rgba(255,255,255,0.09)",
                    cursor: text.trim() && !sending ? "pointer" : "default",
                    display: "flex", alignItems: "center", justifyContent: "center",
                  }}
                >
                  <SendIcon size={19} color={text.trim() ? colors.playRed : colors.textMuted} />
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
