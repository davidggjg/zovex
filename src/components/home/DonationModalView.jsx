import { colors, btnMetal, btnGhost, rimmed } from "@/theme/tokens";

export default function DonationModalView({ onContinue }) {
  return (
    <div style={{ position: "fixed", inset: 0, background: "rgba(6,6,8,0.86)", backdropFilter: "blur(10px)", WebkitBackdropFilter: "blur(10px)", zIndex: 9998, display: "flex", alignItems: "center", justifyContent: "center", padding: 20 }} dir="rtl">
      <div className="zv-pop" style={{ ...rimmed(colors.surface), borderRadius: 36, padding: "28px 26px 24px", maxWidth: 390, width: "100%", textAlign: "center", boxShadow: "0 40px 80px -20px #000" }}>
        <img src={`${import.meta.env.BASE_URL}zovex-icon.png`} alt="" width="84" height="84" style={{ margin: "0 auto 14px" }} />
        <h2 style={{ fontSize: 23, fontWeight: 800, margin: "0 0 10px", color: colors.text }}>עזרו לנו לשפר את האתר</h2>
        <p style={{ fontSize: 15, color: colors.textSecondary, margin: "0 0 20px", lineHeight: 1.7 }}>
          ZOVEX פועל ללא מטרות רווח ובהתנדבות מלאה.<br/>
          תרומה קטנה תעזור לנו לשפר את איכות האתר,<br/>
          לשדרג את הנגנים ולהוסיף עוד תכנים כיפיים לצפייה 💙
        </p>
        <a href="https://www.bitpay.co.il/app/me/F062649F-7124-4CDF-88DD-A1FEA14185EB" target="_blank" rel="noreferrer" style={{ ...btnMetal, display: "block", padding: "15px 0", fontSize: 16.5, textDecoration: "none", marginBottom: 10 }}>
          תרום בביט
        </a>
        <button onClick={onContinue} style={{ ...btnGhost, width: "100%", padding: "14px 0", fontSize: 15.5 }}>
          המשך לצפייה
        </button>
      </div>
    </div>
  );
}
