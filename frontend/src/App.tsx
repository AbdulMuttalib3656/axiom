import { Link, NavLink, Route, Routes, Navigate, useNavigate } from 'react-router-dom';
import { useEffect } from 'react';
import { copy } from './copy';
import { useApi, useTheme } from './hooks';
import { api } from './api/client';
import { BrandMark, Icon } from './components';
import Overview from './pages/Overview';
import Policies from './pages/Policies';
import Experiments from './pages/Experiments';
import Results from './pages/Results';
import Witnesses from './pages/Witnesses';
import Comparison from './pages/Comparison';
import Adapters from './pages/Adapters';
import Settings from './pages/Settings';

// [path, label, icon, workflow step]. Labels come from copy.nav; the order follows the workflow a new user walks through.
const WORKFLOW: Array<[string, string, string, number]> = [['/policies', copy.nav[1], 'policy', 1], ['/adapters', copy.nav[6], 'adapter', 2], ['/experiments', copy.nav[2], 'play', 3], ['/results', copy.nav[3], 'list', 4], ['/witnesses', copy.nav[4], 'lens', 5], ['/comparison', copy.nav[5], 'grid', 6]];
const KEYS: Record<string, string> = { o: '/', p: '/policies', e: '/experiments', r: '/results', w: '/witnesses', c: '/comparison', a: '/adapters', s: '/settings' };

function Item({ to, label, icon, step }: { to: string; label: string; icon: string; step?: number }) {
  return (
    <NavLink to={to} end={to === '/'} className={({ isActive }) => `nav${isActive ? ' active' : ''}`} title={copy.navHint[label]}>
      <span className="ico"><Icon name={icon} /></span>
      <span className="label">{step ? <span className="num" aria-hidden="true">{step}</span> : null}{label}</span>
      <span className="sub" aria-hidden="true">{copy.navHint[label]}</span>
    </NavLink>
  );
}

export default function App() {
  const { theme, setTheme } = useTheme(); const nav = useNavigate();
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
        <Link to="/" className="brand" aria-label="AXIOM home"><BrandMark /><span><span className="word">AXIOM</span><span className="tag">Policy differential testing</span></span></Link>
        <Item to="/" label={copy.nav[0]} icon="home" />
        <div className="group" aria-hidden="true">Workflow</div>
        {WORKFLOW.map(([to, label, icon, step]) => <Item key={to} to={to} label={label} icon={icon} step={step} />)}
        <div className="group" aria-hidden="true">System</div>
        <Item to="/settings" label={copy.nav[7]} icon="gear" />
        <div className="foot">
          <span className="grow">{health.data ? `v${health.data.version}` : ''}</span>
          <button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>{theme === 'dark' ? 'Light' : 'Dark'}</button>
        </div>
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
