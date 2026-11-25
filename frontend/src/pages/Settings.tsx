import { api } from '../api/client';
import { ErrorBanner, Kv, Panel, Loading } from '../components';
import { copy } from '../copy';
import { useApi, useTheme } from '../hooks';
import Page from './Layout';

export default function Settings() {
  const cfg = useApi(['config'], () => api.getConfig()); const health = useApi(['health'], () => api.getHealth()); const prov = useApi(['provider'], () => api.getProviderStatus());
  const { theme, setTheme } = useTheme();
  const c = cfg.data;
  return (
    <Page title={copy.settings.title} lede={copy.lede.settings}>
      <ErrorBanner error={(cfg.error ?? health.error ?? prov.error) as Error | null} onRetry={() => { void cfg.refetch(); void health.refetch(); void prov.refetch(); }} />
      {!c ? (cfg.isLoading ? <Loading /> : null) : (
        <div className="cols2">
          <Panel title="Runtime"><Kv rows={[['Version', c.version], ['IR version', c.ir_version], ['Adapter protocol', c.adapter_protocol_version], ['Database schema', c.schema_version], ['Python', c.python_version], ['Platform', c.platform],
            ['Database file', <code key="d">{c.db_file}</code>], ['Bind address', c.bind], ['Allowed adapter hosts', c.adapter_allowed_hosts.join(', ')],
            ['API', health.data ? health.data.status : '—'], ['Worker', health.data ? (health.data.worker.state === 'idle' ? 'idle' : 'running') : '—']]} /></Panel>
          <div className="stack">
            <Panel title="Provider">
              <Kv rows={[['Groq', prov.data ? (prov.data.groq.configured ? `Configured (${prov.data.groq.model})` : copy.settings.groqOff) : '—']]} />
              <div className="hint" style={{ marginTop: 6 }}>Groq is optional. It drafts policies, suggests scenarios and explains findings; it never decides ALLOW/DENY. See API_KEYS.md.</div>
            </Panel>
            <Panel title="Appearance"><div className="row"><label className="inline"><input type="radio" name="theme" checked={theme === 'dark'} onChange={() => setTheme('dark')} />Dark</label><label className="inline"><input type="radio" name="theme" checked={theme === 'light'} onChange={() => setTheme('light')} />Light</label></div></Panel>
          </div>
          <Panel title="Limits"><Kv rows={Object.entries(c.limits).map(([k, v]) => [k.replace(/_/g, ' '), v.toLocaleString()] as [string, string])} /></Panel>
        </div>)}
    </Page>
  );
}
