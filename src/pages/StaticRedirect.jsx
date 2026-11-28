import Legal from './Legal';

// ‎/Privacy‎, ‎/APP‎ וכו': השרת מבחין בין אותיות גדולות לקטנות, ולכן כתובת
// כזו (כמו שנשלחה בוואטסאפ) מגיעה לאתר ולא לעמוד הסטטי. כאן מפנים לעמוד
// הנכון. אם כבר נמצאים בכתובת הנכונה והעמוד הסטטי לא נמצא — לא מפנים שוב
// (אחרת לולאת רענון), אלא מציגים את מסמך הפרטיות מתוך האתר.
export default function StaticRedirect({ to, doc }) {
  if (typeof window !== 'undefined' && window.location.pathname !== to) {
    window.location.replace(to + window.location.search + window.location.hash);
    return null;
  }
  return doc ? <Legal /> : null;
}
