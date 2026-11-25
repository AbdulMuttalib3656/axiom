import { NavLink, Route, Routes, Navigate, useNavigate } from 'react-router-dom';
import { useEffect } from 'react';
import { copy } from './copy';
import { useApi, useTheme } from './hooks';
import { api } from './api/client';
import Overview from './pages/Overview';
import Policies from './pages/Policies';
import Experiments from './pages/Experiments';
import Results from './pages/Results';
import Witnesses from './pages/Witnesses';
import Comparison from './pages/Comparison';
import Adapters from './pages/Adapters';
import Settings from './pages/Settings';

const ROUTES: Array<[string, string]> = [['/', copy.nav[0]], ['/policies', copy.nav[1]], ['/experiments', copy.nav[2]], ['/results', copy.nav[3]], ['/witnesses', copy.nav[4]], ['/comparison', copy.nav[5]], ['/adapters', copy.nav[6]], ['/settings', copy.nav[7]]];
const KEYS: Record<string, string> = { o: '/', p: '/policies', e: '/experiments', r: '/results', w: '/witnesses', c: '/comparison', a: '/adapters', s: '/settings' };

export default function App() {
  const { theme } = useTheme(); const nav = useNavigate();
  const health = useApi(['health'], () => api.getHealth(), { poll: () => 15000 });
  useEffect(() => {          // "g" then a letter navigates between pages
    let armed = false, t: ReturnType<typeof setTimeout>;
    const f = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName; if (['INPUT', 'TEXTAREA', 'SELECT'].includes(tag) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (armed && KEYS[e.key]) { nav(KEYS[e.key]); armed = false; return; }
      armed = e.key === 'g'; clearTimeout(t); t = setTimeout(() => { armed = false; }, 1200);
    };
    window.addEventListener('keydown', f); return () => window.removeEventListener('keydown', f);
  }, [nav]);
  return (
    <div className="app" data-theme-name={theme}>
      <nav className="rail" aria-label="Main">
        <div className="brand">AXIOM</div>
        {ROUTES.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => (isActive ? 'active' : '')} title={label}><span className="label">{label}</span><span aria-hidden className="sr" /></NavLink>)}
        <div className="foot">{health.data ? `v${health.data.version} · schema ${health.data.db.schema_version}` : ''}</div>
      </nav>
      <main className="main">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/policies" element={<Policies />} />
          <Route path="/experiments/*" element={<Experiments />} />
          <Route path="/results" element={<Results />} />
          <Route path="/witnesses" element={<Witnesses />} />
          <Route path="/comparison" element={<Comparison />} />
          <Route path="/adapters" element={<Adapters />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
