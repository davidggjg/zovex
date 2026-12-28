import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getLegalDocs, getUpdated } from '../config/legal';
import { t, getLanguage, setLanguage } from '../i18n';
import { colors, btnGhost, chip } from '@/theme/tokens';
import Logo from '@/components/home/Logo';

// דפי המידע של האתר: אודות, תנאי שימוש, פרטיות, זכויות יוצרים.
// עד עכשיו הם היו קיימים רק באפליקציה — האתר, שהוא הדלת הראשית, לא הציג
// אותם כלל ולא היה אליהם אפילו קישור.
export default function Legal() {
  const docs = getLegalDocs();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const wanted = params.get('doc');
  const [idx, setIdx] = useState(() => {
    const i = docs.findIndex(d => d.key === wanted);
    return i >= 0 ? i : 0;
  });
  const doc = docs[idx] || docs[0];

  const pick = i => {
    setIdx(i);
    setParams({ doc: docs[i].key });   // כתובת שאפשר לשלוח למישהו
  };

  return (
    <div style={{ minHeight: '100vh', color: colors.text,
                  background: `radial-gradient(90% 420px at 100% 0%, rgba(194,10,18,0.36), transparent 70%), ${colors.bg}` }}>
      <header style={{
        position: 'sticky', top: 0, zIndex: 10, padding: '14px 16px',
        background: 'rgba(10,10,12,0.82)', backdropFilter: 'blur(18px)',
        borderBottom: '1px solid rgba(255,255,255,0.08)',
        display: 'flex', alignItems: 'center', gap: 12,
      }}>
        <h1 onClick={() => nav('/')}
          style={{ margin: 0, cursor: 'pointer', lineHeight: 1 }}><Logo size={27} /></h1>
        <div style={{ flex: 1 }} />
        <button
          onClick={() => setLanguage(getLanguage() === 'he' ? 'en' : 'he')}
          title={t('common.language')}
          style={{ ...btnGhost, padding: '10px 16px', fontSize: 14 }}>
          {getLanguage() === 'he' ? 'EN' : 'עב'}
        </button>
      </header>

      <div style={{ maxWidth: 820, margin: '0 auto', padding: '18px 16px 60px' }}>
        {/* לשוניות. נגללות לרוחב בנייד במקום להצטמצם לטקסט לא קריא. */}
        <div style={{ display: 'flex', gap: 8, overflowX: 'auto', paddingBottom: 14 }}>
          {docs.map((d, i) => (
            <button key={d.key} onClick={() => pick(i)}
              style={chip(i === idx)}>{d.tab}</button>
          ))}
        </div>

        <h2 style={{ fontSize: 32, fontWeight: 800, letterSpacing: '-0.02em', margin: '12px 0 4px' }}>{doc.title}</h2>
        <div style={{ color: colors.textMuted, fontSize: 13, marginBottom: 22 }}>
          {getLanguage() === 'he' ? 'עודכן' : 'Updated'}: {getUpdated()}
        </div>

        {doc.sections.map(([heading, paras], i) => (
          <section key={i} style={{ marginBottom: 12, background: 'rgba(17,18,22,0.86)', border: `1px solid ${colors.border}`, borderRadius: 28, padding: '20px 22px 12px' }}>
            <h3 style={{ fontSize: 18, fontWeight: 700, color: colors.text, margin: '0 0 8px' }}>
              {heading}
            </h3>
            {paras.map((p, j) => (
              <p key={j} style={{ fontSize: 15, lineHeight: 1.75, color: colors.textSecondary,
                                  margin: '0 0 10px', whiteSpace: 'pre-line' }}>{p}</p>
            ))}
          </section>
        ))}
      </div>
    </div>
  );
}
