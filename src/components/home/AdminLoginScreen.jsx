import { useState } from "react";
import { colors, btnMetal, rimmed } from "@/theme/tokens";
import Logo from "./Logo";

// קודי כניסה לפאנל ניהול — מאוחסנים כ-SHA-256 hash (חד-כיווני) ולא כטקסט גלוי
const PIN_HASH = "8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92";
const LETTER_HASH = "ec16ba3d1a06d5fc8356030cefd2cc72f654217c6260401afd25e02cac369a52";

async function sha256(text) {
  const enc = new TextEncoder().encode(text);
  const buf = await crypto.subtle.digest("SHA-256", enc);
  return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, "0")).join("");
}

export default function AdminLoginScreen({ onSuccess, onCancel }) {
  const [pinInput, setPinInput] = useState("");
  const [letterInput, setLetterInput] = useState("");
  const [loginError, setLoginError] = useState("");

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100vh", background: `radial-gradient(100% 50% at 100% 0%, rgba(194,10,18,0.42), transparent 70%), ${colors.bg}`, padding: 20, direction: "rtl" }}>
      <div style={{ ...rimmed(colors.surface), padding: "34px 30px", borderRadius: 36, width: 360, maxWidth: "100%", boxShadow: "0 40px 80px -20px #000" }}>
        <div style={{ textAlign: "center", marginBottom: 10 }}><Logo size={34} /></div>
        <h2 style={{ color: colors.text, textAlign: "center", marginBottom: 24, fontSize: 22, fontWeight: 800 }}>כניסת מנהל</h2>
        <div style={{ marginBottom: 16 }}>
          <label style={{ color: colors.textSecondary, fontSize: 13.5, fontWeight: 600, display: "block", marginBottom: 7 }}>קוד PIN</label>
          <input className="zv-in" type="password" inputMode="numeric" value={pinInput} onChange={e => setPinInput(e.target.value)} placeholder="קוד PIN" style={{ width: "100%", padding: "14px 20px", borderRadius: 999, border: `1px solid ${colors.glassBorder}`, background: "#0D0E11", color: "#fff", fontSize: 16, outline: "none", boxSizing: "border-box" }} />
        </div>
        <div style={{ marginBottom: 22 }}>
          <label style={{ color: colors.textSecondary, fontSize: 13.5, fontWeight: 600, display: "block", marginBottom: 7 }}>קוד אותיות</label>
          <input className="zv-in" type="password" value={letterInput} onChange={e => setLetterInput(e.target.value.toUpperCase())} placeholder="קוד אותיות" style={{ width: "100%", padding: "14px 20px", borderRadius: 999, border: `1px solid ${colors.glassBorder}`, background: "#0D0E11", color: "#fff", fontSize: 16, outline: "none", boxSizing: "border-box" }} />
        </div>
        {loginError && <p style={{ color: colors.primaryHi, textAlign: "center", marginBottom: 14, fontSize: 14 }}>{loginError}</p>}
        <button onClick={async () => {
          const [pinH, letH] = await Promise.all([sha256(pinInput), sha256(letterInput)]);
          if (pinH === PIN_HASH && letH === LETTER_HASH) onSuccess();
          else setLoginError("קודים שגויים.");
        }} style={{ ...btnMetal, width: "100%", padding: 15, fontSize: 16.5 }}>כניסה</button>
        <button onClick={onCancel} style={{ width: "100%", background: "none", color: colors.textSecondary, border: "none", padding: 10, marginTop: 8, cursor: "pointer", fontSize: 14 }}>ביטול</button>
      </div>
    </div>
  );
}
