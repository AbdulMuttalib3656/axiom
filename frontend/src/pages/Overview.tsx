import { Fragment, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { ApiError } from '../api/http';
import { DataTable, ErrorBanner, Health, Icon, Loading, Outcome, Panel, StatusChip, Term } from '../components';
import { copy } from '../copy';
import { useApi, useStoredFlag } from '../hooks';
import { startSample } from '../sample';
import { fmtTime } from '../util';
import Page from './Layout';

/** Runs the sample end to end and opens the experiment page, showing each setup step while it works. */
export function SampleButton({ big = true }: { big?: boolean }) {
  const nav = useNavigate(); const qc = useQueryClient();
  const [step, setStep] = useState(-1); const [err, setErr] = useState<Error | null>(null);
  const busy = step >= 0;
  const run = async () => {
    setErr(null); setStep(0);
    try {
      const id = await startSample(setStep);
      await qc.invalidateQueries({ queryKey: ['overview'] });
      nav(`/experiments/${id}`);
    } catch (e) { setErr(e instanceof Error ? e : new ApiError(0)); setStep(-1); }
  };
  return (
    <div className="stack">
      <div className="cta">
        <button className={`primary ${big ? 'big' : ''}`} onClick={run} disabled={busy}><Icon name="play" size={16} />{busy ? copy.sample.running : copy.intro.sample}</button>
      </div>
      {busy && <ol className="sample-steps" aria-live="polite">{copy.sample.steps.map((s, i) => <li key={s} className={i < step ? 'done' : i === step ? 'now' : ''}>{i < step ? <Icon name="check" size={14} /> : <span style={{ width: 14 }} />}{s}</li>)}</ol>}
      {err && <ErrorBanner error={err} />}
    </div>
  );
}

export default function Overview() {
  const q = useApi(['overview'], () => api.getOverview(), { poll: () => 5000 });
  const o = q.data;
  const hasRuns = !!o && Object.values(o.counts.experiments).some((n) => n > 0);
  const [introOpen, setIntroOpen] = useStoredFlag('axiom.intro', true);
  const showIntro = !hasRuns || introOpen;
  return (
    <Page title="Overview" lede={copy.lede.overview} actions={hasRuns ? <button onClick={() => setIntroOpen(!introOpen)}>{introOpen ? copy.intro.hide : copy.intro.show}</button> : undefined}>
      <ErrorBanner error={q.error as Error | null} onRetry={() => q.refetch()} />
      {showIntro && (
        <>
          <section className="hero" aria-labelledby="intro-title">
            <div>
              <div className="eyebrow">{copy.intro.eyebrow}</div>
              <h2 className="big" id="intro-title">{copy.intro.title}</h2>
              <p>{copy.intro.body}</p>
              <div className="cta"><SampleButton /><Link className="btn big" to="/policies?new=1">{copy.intro.own}</Link></div>
            </div>
            <div className="aside">
              <h2 style={{ margin: 0 }}>What the sample does</h2>
              <div className="note">{copy.intro.sampleNote}</div>
              <div className="note">You will land on the run, then see the cases where the buggy copy <Term k="Over-permissive">allows a transfer the policy denies</Term>, each shrunk to a small <Term k="Witness">witness</Term>.</div>
            </div>
          </section>
          <section aria-label={copy.intro.howTitle}>
            <h3 style={{ marginTop: 0 }}>{copy.intro.howTitle}</h3>
            <div className="steps">{copy.steps.map((s) => (
              <Link key={s.n} to={s.to} className="step"><span className="n">{s.n}</span><span className="t">{s.title}</span><span className="b">{s.body}</span></Link>))}</div>
          </section>
        </>)}
      {!o ? (q.isLoading ? <Loading /> : null) : (
        <>
          {hasRuns && (
            <div className="stats">
              <div className="stat"><div className="v">{o.counts.policies}</div><div className="l">Policies ({o.counts.policy_versions} versions)</div></div>
              <div className="stat"><div className="v">{Object.values(o.counts.experiments).reduce((a, b) => a + b, 0)}</div><div className="l">Experiments</div></div>
              <div className="stat"><div className="v">{o.counts.findings.semantic_divergence ?? 0}</div><div className="l"><Term k="Disagreement">Disagreements found</Term></div></div>
              <div className="stat"><div className="v">{o.counts.witnesses}</div><div className="l"><Term k="Witness">Witnesses</Term></div></div>
            </div>)}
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
              { key: 'ad', header: 'Implementation', render: (f) => f.adapter_name },
              { key: 'cl', header: 'Finding', render: (f) => (f.direction ? copy.directions[f.direction] : copy.classes[f.class]) },
              { key: 'o', header: 'Policy says', render: (f) => <Outcome v={f.oracle_outcome} /> },
              { key: 'a', header: 'Implementation says', render: (f) => <Outcome v={f.adapter_outcome} /> },
              { key: 'w', header: '', render: (f) => (f.has_witness ? <Link to={`/witnesses?finding=${f.id}`}>Witness</Link> : '') }]} />
          </Panel>
          <div className="cols2">
            <Panel title={copy.intro.whoTitle}>
              <ul className="who">{copy.who.map(([b, t]) => <li key={b}><strong>{b}</strong> {t}</li>)}</ul>
            </Panel>
            <Panel title={copy.intro.glossaryTitle}>
              <dl className="glossary">{Object.entries(copy.glossary).map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl>
            </Panel>
          </div>
          <div className="cols2">
            <Panel title="Implementations" actions={<Link to="/adapters">Manage</Link>}>
              {o.adapters.filter((a) => a.category === 'external').length === 0 && <div className="muted" style={{ marginBottom: 8 }}>{copy.overview.noExternal} Connect your own system under Adapters.</div>}
              <DataTable rows={o.adapters.filter((a) => a.category !== 'seeded_fault' && a.category !== 'equivalent_variant')} rowKey={(a) => a.id} cols={[
                { key: 'n', header: 'Name', render: (a) => a.name }, { key: 'k', header: 'Kind', render: (a) => copy.adapters.category[a.category] },
                { key: 'h', header: 'Health', render: (a) => <Health h={a.health} /> }]} />
              <div className="hint" style={{ marginTop: 8 }}>Also available for practice: {o.adapters.filter((a) => a.category === 'seeded_fault').length} deliberately buggy copies and {o.adapters.filter((a) => a.category === 'equivalent_variant').length} equivalent rewrites.</div>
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
