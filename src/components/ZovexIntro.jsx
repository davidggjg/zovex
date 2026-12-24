import { useRef, useEffect, useState } from "react";
import { cinemaHtml } from "./cinema";
import { WALL_ART, WALL_LOGO, WALL_FONT, loadWall } from "./cinemaAssets";

// ── פתיח קולנועי ל-ZOVEX (זהה לאפליקציה) ────────────────────────────────────
// מסך קולנוע קעור מלא בתמונות של סרטים וסדרות, הלוגו נוחת באמצע, ו"הבידור
// מתחיל" עולה. כל הציור ב-cinema.js — אותו קובץ בדיוק כמו באפליקציה — ומוצג
// ב-iframe (srcDoc). משחק פעם אחת, אפשר לגעת כדי לדלג.
export default function ZovexIntro({ onDone }) {
  const done = useRef(false);
  const finish = () => {
    if (done.current) return;
    done.current = true;
    onDone && onDone();
  };
  const [html] = useState(() => cinemaHtml({
    posters: loadWall(), art: WALL_ART, logo: WALL_LOGO, font: WALL_FONT,
  }));

  useEffect(() => {
    const onMessage = (e) => { if (e.data === "introDone") finish(); };
    window.addEventListener("message", onMessage);
    // רשת ביטחון: אם מסיבה כלשהי ההודעה לא מגיעה, ממשיכים אחרי 7 שניות.
    const timer = setTimeout(finish, 7000);
    return () => { window.removeEventListener("message", onMessage); clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <iframe
      title="ZOVEX"
      srcDoc={html}
      style={{
        position: "fixed", inset: 0, zIndex: 9999, border: "none",
        width: "100%", height: "100%", background: "#050506",
      }}
    />
  );
}
