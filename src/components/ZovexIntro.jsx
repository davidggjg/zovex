import { useRef, useEffect, useState } from "react";
import { cinemaHtml } from "./cinema";
import { WALL_LOGO, WALL_FONT, wallArt, loadWall, prepareWall, fetchWall, pushWall } from "./cinemaAssets";

// ── פתיח קולנועי ל-ZOVEX (זהה לאפליקציה) ────────────────────────────────────
// מסך קולנוע קעור מלא בתמונות של סרטים וסדרות, הלוגו נוחת באמצע, ו"הבידור
// מתחיל" עולה. כל הציור ב-cinema.js — אותו קובץ בדיוק כמו באפליקציה — ומוצג
// ב-iframe (srcDoc). משחק פעם אחת, אפשר לגעת כדי לדלג.
export default function ZovexIntro({ onDone }) {
  const done = useRef(false);
  const frame = useRef(null);
  const finish = () => {
    if (done.current) return;
    done.current = true;
    onDone && onDone();
  };
  const [html, setHtml] = useState("");

  // ממתינים רגע לפוסטרים של היום (TMDB, דרך השרת) כדי שהפתיח יתחיל איתם. רשת
  // איטית: מתחילים באיורים, והפוסטרים מחליפים אותם תוך כדי.
  useEffect(() => {
    let alive = true;
    prepareWall(2000).then(list => {
      if (!alive) return;
      const posters = list.length ? list : loadWall();
      setHtml(cinemaHtml({ posters, art: wallArt(), logo: WALL_LOGO, font: WALL_FONT }));
      if (!posters.length) fetchWall().then(late => { if (alive) pushWall(frame, late); });
    });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    const onMessage = (e) => { if (e.data === "introDone") finish(); };
    window.addEventListener("message", onMessage);
    // רשת ביטחון: אם מסיבה כלשהי ההודעה לא מגיעה, ממשיכים אחרי 8.5 שניות.
    const timer = setTimeout(finish, 8500);
    return () => { window.removeEventListener("message", onMessage); clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <iframe
      ref={frame}
      title="ZOVEX"
      srcDoc={html || undefined}
      style={{
        position: "fixed", inset: 0, zIndex: 9999, border: "none",
        width: "100%", height: "100%", background: "#050506",
      }}
    />
  );
}
