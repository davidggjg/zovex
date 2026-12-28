import { BrowserRouter as Router, Route, Routes } from 'react-router-dom';
import Home from './pages/Home';
import Legal from './pages/Legal';
import StaticRedirect from './pages/StaticRedirect';
import TvNavigation from './components/home/TvNavigation';

export default function App() {
  // ה-basename נגזר מ-base של הבנייה: ב-GitHub Pages בונים עם base=/zovex/
  // וב-VPS (שמגיש מהשורש) בונים עם --base=/ — כך אותו קוד מתאים לשניהם בלי
  // לתקן מחרוזות ב-bundle אחרי הבנייה.
  return (
    <Router basename={import.meta.env.BASE_URL}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/legal" element={<Legal />} />
        {/* עמודים סטטיים (עם תמונת שיתוף משלהם) — הפניה לכתובת הקנונית */}
        <Route path="/privacy" element={<StaticRedirect to="/privacy/" doc />} />
        <Route path="/app" element={<StaticRedirect to="/app/" />} />
        <Route path="/:slug" element={<Home />} />
        <Route path="/:slug/:episode" element={<Home />} />
      </Routes>
      {/* לא מרנדר כלום. נדלק רק כשהאתר נפתח בטלוויזיה. */}
      <TvNavigation />
    </Router>
  );
}
