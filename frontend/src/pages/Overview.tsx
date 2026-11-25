import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { ErrorBanner, Panel, DataTable, StatusChip, Health, Loading, Outcome } from '../components';
import { copy } from '../copy';
import { useApi } from '../hooks';
import { fmtTime } from '../util';
import Page from './Layout';

export default function Overview() {
  const q = useApi(['overview'], () => api.getOverview(), { poll: () => 5000 });
  const o = q.data;
  return (
    <Page title="Overview">
      <ErrorBanner error={q.error as Error | null} onRetry={() => q.refetch()} />
      {!o ? (q.isLoading ? <Loading /> : null) : (
        <>
          <div className="cols3">
            <Panel title={copy.overview.policies}>
              {o.counts.policies === 0 ? <div className="muted">{copy.overview.noPolicies} <Link to="/policies">Create a policy</Link></div> :
                <dl className="kv"><dt>Policies</dt><dd>{o.counts.policies}</dd><dt>Versions</dt><dd>{o.counts.policy_versions}</dd></dl>}
            </Panel>
            <Panel title={copy.overview.experiments}>
              {Object.values(o.counts.experiments).every((n) => n === 0) ? <div className="muted">{copy.overview.noExperiments}</div> :
                <dl className="kv">{Object.entries(o.counts.experiments).map(([k, v]) => <><dt key={`a${k}`}>{copy.status[k]}</dt><dd key={`b${k}`}>{v}</dd></>)}</dl>}
            </Panel>
            <Panel title={copy.overview.findings}>
              {Object.values(o.counts.findings).every((n) => n === 0) ? <div className="muted">{copy.overview.noFindings}</div> :
                <dl className="kv">{Object.entries(o.counts.findings).map(([k, v]) => <><dt key={`a${k}`}>{copy.classes[k]}</dt><dd key={`b${k}`}>{v}</dd></>)}<dt>Witnesses</dt><dd>{o.counts.witnesses}</dd></dl>}
            </Panel>
          </div>
          <Panel title="Recent experiments" actions={<Link to="/experiments">All experiments</Link>}>
            <DataTable rows={o.recent_experiments} rowKey={(e) => e.id} empty={copy.overview.noExperiments} cols={[
              { key: 'name', header: 'Name', render: (e) => <Link to={`/experiments/${e.id}`}>{e.name}</Link> },
              { key: 'policy', header: 'Policy', render: (e) => `${e.policy_name} v${e.policy_version}` },
              { key: 'status', header: 'Status', render: (e) => <StatusChip s={e.status} /> },
              { key: 'strategy', header: 'Strategy', render: (e) => copy.strategy[e.strategy] },
              { key: 'cases', header: 'Cases', num: true, render: (e) => `${e.counts.cases} / ${e.case_budget}` },
              { key: 'div', header: 'Differing', num: true, render: (e) => e.counts.divergences },
              { key: 'created', header: 'Created', render: (e) => fmtTime(e.created_at) }]} />
          </Panel>
          <Panel title="Recent findings" actions={<Link to="/results">Results</Link>}>
            <DataTable rows={o.recent_findings} rowKey={(f) => f.id} empty={copy.overview.noFindings} cols={[
              { key: 'exp', header: 'Experiment', render: (f) => <Link to={`/results?experiment=${f.experiment_id}`}>{f.experiment_name}</Link> },
              { key: 'n', header: 'Case', num: true, render: (f) => f.ordinal },
              { key: 'ad', header: 'Adapter', render: (f) => f.adapter_name },
              { key: 'cl', header: 'Class', render: (f) => copy.classes[f.class] },
              { key: 'o', header: 'Oracle', render: (f) => <Outcome v={f.oracle_outcome} /> },
              { key: 'a', header: 'Adapter', render: (f) => <Outcome v={f.adapter_outcome} /> }]} />
          </Panel>
          <div className="cols2">
            <Panel title={copy.overview.adapters} actions={<Link to="/adapters">Manage</Link>}>
              {o.adapters.filter((a) => a.category === 'external').length === 0 && <div className="muted" style={{ marginBottom: 8 }}>{copy.overview.noExternal}</div>}
              <DataTable rows={o.adapters.filter((a) => a.category !== 'seeded_fault' && a.category !== 'equivalent_variant')} rowKey={(a) => a.id} cols={[
                { key: 'n', header: 'Name', render: (a) => a.name }, { key: 'k', header: 'Category', render: (a) => copy.adapters.category[a.category] },
                { key: 'h', header: 'Health', render: (a) => <Health h={a.health} /> }]} />
              <div className="hint" style={{ marginTop: 6 }}>{o.adapters.filter((a) => a.category === 'seeded_fault').length} seeded-fault and {o.adapters.filter((a) => a.category === 'equivalent_variant').length} equivalent-variant adapters are also registered.</div>
            </Panel>
            <Panel title={copy.overview.system}>
              <dl className="kv">
                <dt>API</dt><dd>{o.system.status}</dd><dt>Database</dt><dd>schema {o.system.db.schema_version}</dd>
                <dt>Worker</dt><dd>{o.system.worker.state === 'idle' ? 'idle' : `running${o.system.worker.active_experiment_id ? ' ' + o.system.worker.active_experiment_id.slice(0, 8) : ''}`}</dd>
                <dt>Uptime</dt><dd>{o.system.uptime_s} s</dd></dl>
            </Panel>
          </div>
        </>)}
    </Page>
  );
}
