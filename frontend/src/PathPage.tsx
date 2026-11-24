import React, { useEffect, useState } from 'react';
import { ArrowUpRight, Check } from 'lucide-react';
import { api, money, patch, shortDate } from './lib/api';
import { Card, Empty, Notice, Progress, Skeleton, useLoad } from './components/ui';

type Month = { month: string; secured_cents: number; planned_cents: number; possible_cents: number; items: string[] };
type Mover = { kind: 'opportunity' | 'project' | 'invoice'; id: number; title: string; why: string; value_cents: number | null; hours: number | null; verdict: string | null; needs_value?: boolean };
export type PathData = {
  target_cents: number | null; current_cents: number; basis: 'records' | 'estimate' | 'none'; year_average_cents: number; progress_percent: number | null; gap_cents: number | null;
  first_step: { fraction: number; cents: number } | null; monthly_expenses_cents: number | null; day_job_income_cents: number | null; leave_by: string | null;
  pace: { status: 'ahead' | 'on_pace' | 'behind' | 'no_date'; expected_cents: number | null; monthly_step_cents: number | null; months_left: number | null };
  history: { month: string; logged_cents: number; entered_cents: number; total_cents: number }[];
  forecast: { months: Month[]; reaches_target_month: string | null; odds: Record<string, number>; odds_source: string; unconfirmed_values: number };
  movers: Mover[]; gaps: string[]; results: { won: number; rejected: number; no_reply: number; withdrawn: number; decided: number; waiting: number; win_rate: number | null; won_cents: number };
  free_hours_next_30: number; focus: { project: string; until: string | null }[];
};

const monthName = (month: string, style: 'short' | 'narrow' | 'long' = 'short') => new Date(`${month}-15T12:00:00`).toLocaleDateString(undefined, { month: style, ...(style === 'long' ? { year: 'numeric' as const } : {}) });
const PACE = { ahead: ['Ahead of pace', 'teal'], on_pace: ['On pace', 'teal'], behind: ['Behind pace', 'ember'], no_date: ['No date set', ''] } as const;
const SERIES = [['secured_cents', 'Secured', 'path-secured'], ['planned_cents', 'Planned', 'path-planned'], ['possible_cents', 'Possible', 'path-possible']] as const;

function Forecast({ months, target }: { months: Month[]; target: number | null }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const totals = months.map(row => row.secured_cents + row.planned_cents + row.possible_cents);
  const top = Math.max(1, target || 0, ...totals) * 1.08;
  const active = hovered === null ? null : months[hovered];
  return <div>
    <div className="path-legend">{SERIES.map(([, label, css]) => <span key={css}><i className={css} /> {label}</span>)}{target ? <span><i className="path-target-key" /> Target {money(target)}</span> : null}</div>
    <div className="path-chart" role="img" aria-label="Forecast creative income for the next twelve months, against your target. A table follows.">
      {target ? <div className="path-target" style={{ bottom: `${target / top * 100}%` }} /> : null}
      {months.map((row, index) => <div className="path-column" key={row.month} onMouseEnter={() => setHovered(index)} onMouseLeave={() => setHovered(null)} onClick={() => setHovered(index)}>
        <div className="path-stack" style={{ height: `${totals[index] / top * 100}%` }}>
          {[...SERIES].reverse().map(([key, , css]) => row[key] > 0 && <i key={key} className={css} style={{ flexGrow: row[key] }} />)}
        </div>
      </div>)}
    </div>
    <div className="path-axis meta">{months.map(row => <span key={row.month}>{monthName(row.month, 'narrow')}</span>)}</div>
    <p className="meta path-readout">{active ? <><b>{monthName(active.month, 'long')}:</b> {money(active.secured_cents)} secured, {money(active.planned_cents)} planned, {money(active.possible_cents)} possible{active.items.length ? ` · ${[...new Set(active.items)].slice(0, 3).join(', ')}` : ''}</> : 'Hover or tap a month for the breakdown.'}</p>
    <details className="path-table"><summary className="meta">See as a table</summary>
      <table><thead><tr><th>Month</th><th>Secured</th><th>Planned</th><th>Possible</th></tr></thead><tbody>{months.map(row => <tr key={row.month}><td>{monthName(row.month, 'long')}</td><td>{money(row.secured_cents)}</td><td>{money(row.planned_cents)}</td><td>{money(row.possible_cents)}</td></tr>)}</tbody></table>
    </details>
  </div>;
}

export function PastIncome({ data, onSaved }: { data: PathData; onSaved: (next: PathData) => void }) {
  const editable = data.history.slice(0, -1);
  const [values, setValues] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState('');
  useEffect(() => { setValues(Object.fromEntries(editable.map(row => [row.month, row.entered_cents ? String(row.entered_cents / 100) : '']))); }, [data.history.length]);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    try {
      const next = await api<PathData>('/path/past-income', { method: 'PUT', body: JSON.stringify({ months: Object.fromEntries(Object.entries(values).map(([month, value]) => [month, Number(value.replace(/[$,\s]/g, '')) || 0])) }) });
      onSaved(next); setNotice('Saved.');
    } catch (e) { setNotice((e as Error).message); }
  }
  return <Card kicker="Your starting point" title="Creative income, last 12 months">
    <p className="muted" style={{ marginBottom: 12 }}>Rough totals are fine. Add anything not already logged under Money, such as work from before you used Starship.</p>
    <form onSubmit={save}>
      <div className="path-months">{editable.map(row => <label key={row.month}>{monthName(row.month)} {row.month.slice(2, 4)}
        <input inputMode="decimal" value={values[row.month] ?? ''} onChange={e => setValues({ ...values, [row.month]: e.target.value })} placeholder={row.logged_cents ? `${row.logged_cents / 100} logged` : '0'} /></label>)}</div>
      <div className="row" style={{ marginTop: 12 }}><button className="btn"><Check size={14} /> Save</button>{notice && <span className="meta">{notice}</span>}</div>
    </form>
  </Card>;
}

function Targets({ data, onSaved }: { data: PathData; onSaved: (next: PathData) => void }) {
  const [form, setForm] = useState({ target: data.target_cents ? String(data.target_cents / 100) : '', leave_by: data.leave_by || '', share: data.first_step ? String(Math.round(data.first_step.fraction * 100)) : '' });
  const [notice, setNotice] = useState('');
  async function save(event: React.FormEvent) {
    event.preventDefault();
    try {
      onSaved(await patch<PathData>('/path', { target: form.target ? Number(form.target) : null, leave_by: form.leave_by || null, first_step_fraction: form.share ? Number(form.share) / 100 : null }));
      setNotice('Saved.');
    } catch (e) { setNotice((e as Error).message); }
  }
  return <Card kicker="The destination" title="What leaving looks like">
    <form onSubmit={save} className="stack" style={{ gap: 12 }}>
      <label>Creative income you need each month<input inputMode="decimal" value={form.target} onChange={e => setForm({ ...form, target: e.target.value })} placeholder="6000" /></label>
      <label>When you'd like to leave<input type="date" value={form.leave_by} onChange={e => setForm({ ...form, leave_by: e.target.value })} /></label>
      <label>First step: cut your day job to this % of your current hours<input inputMode="numeric" value={form.share} onChange={e => setForm({ ...form, share: e.target.value })} placeholder="60" /></label>
      <div className="row"><button className="btn"><Check size={14} /> Save</button>{notice && <span className="meta">{notice}</span>}</div>
    </form>
  </Card>;
}

/** Pace, forecast and what moves you closest. Embedded in Money, it leaves the settings to the Money page. */
export default function PathPage({ onOpenProject, onOpenOpportunities, onOpenMoney, embedded = false }: { onOpenProject: (id: number) => void; onOpenOpportunities: () => void; onOpenMoney: () => void; embedded?: boolean }) {
  const { data, error, setData } = useLoad(() => api<PathData>('/path'));
  if (error && !data) return <Notice error>{error}</Notice>;
  if (!data) return <Card><Skeleton lines={5} /></Card>;
  const [paceLabel, paceTone] = PACE[data.pace.status];
  const open = (item: Mover) => item.kind === 'project' ? onOpenProject(item.id) : item.kind === 'invoice' ? onOpenMoney() : onOpenOpportunities();
  const reaches = data.forecast.reaches_target_month;
  return <div className="stack">
    <div className={embedded ? '' : 'grid-2'} style={{ alignItems: 'start' }}>
      <Card kicker="Path to leaving" title="Against your target">
        {data.target_cents ? <>
          <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-end' }}>
            <div className="money-figure">{money(data.current_cents)}<span className="meta"> / month lately</span></div>
            <span className={`chip ${paceTone}`}>{paceLabel}</span>
          </div>
          <p className="muted" style={{ margin: '4px 0 10px' }}>{data.basis === 'records' ? 'Your average over the last three full months: ' : ''}{data.progress_percent}% of {money(data.target_cents)}. {money(data.gap_cents || 0)} a month to go.</p>
          <Progress value={data.progress_percent || 0} tone="flame" />
          {data.basis === 'estimate' && <p className="meta" style={{ marginTop: 8 }}>Based on the estimate in your targets, because no income is logged yet.</p>}
          {data.pace.status !== 'no_date' && <p style={{ marginTop: 10, fontSize: 14 }}>
            {data.pace.expected_cents !== null && <>To be on pace for {shortDate(data.leave_by)}, you'd be at about {money(data.pace.expected_cents)} today. </>}
            {data.pace.monthly_step_cents ? <>From here that means adding about {money(data.pace.monthly_step_cents)} a month, every month, for {data.pace.months_left} months.</> : null}
          </p>}
          {data.first_step && <p style={{ marginTop: 10, fontSize: 14 }}>First step: {money(data.first_step.cents)} a month replaces the pay you'd give up by cutting your day job to {Math.round(data.first_step.fraction * 100)}%.</p>}
        </> : <Empty title="Name the number">Set the monthly creative income that would let you leave.</Empty>}
      </Card>
      {!embedded && <Targets key={`${data.target_cents}-${data.leave_by}`} data={data} onSaved={setData} />}
    </div>

    {data.focus.length > 0 && <Notice>{data.focus[0].project} is your main focus{data.focus[0].until ? ` until ${shortDate(data.focus[0].until)}` : ''}, so progress here may slow for now. That's expected. You have about {data.free_hours_next_30}h free in the next 30 days.</Notice>}
    {data.gaps.length > 0 && <Card kicker="To make this more accurate" title="What Starship still needs"><div className="list">{data.gaps.map(gap => <div className="list-row" key={gap}><span className="grow">{gap}</span></div>)}</div></Card>}

    <Card kicker="What moves you closest" title="Worth your time next">
      <p className="muted" style={{ marginBottom: 8 }}>Ranked by likely income for the hours it takes. Things that can't fit before they close, or have no dollar figure yet, sit lower.</p>
      {data.movers.length ? <div className="list">{data.movers.map(item => <button className="list-row priority-row" key={`${item.kind}-${item.id}`} onClick={() => open(item)}>
        <span className="grow"><b>{item.title}</b><span className="sub">{item.why}</span></span>
        {item.verdict === 'no' ? <span className="chip ember">No time</span> : item.verdict === 'tight' ? <span className="chip gold">Tight</span> : item.needs_value ? <span className="chip">Add value</span> : item.value_cents ? <span className="mono">{money(item.value_cents)}</span> : null}
        <ArrowUpRight size={14} /></button>)}</div> : <Empty title="Nothing to rank yet">Add opportunities or active projects with what they could earn.</Empty>}
    </Card>

    <Card kicker="The next 12 months" title={reaches ? `Income you can count on reaches your target around ${monthName(reaches, 'long')}` : 'Income you can count on doesn\'t reach your target within 12 months'}>
      <Forecast months={data.forecast.months} target={data.target_cents} />
      <p className="meta" style={{ marginTop: 10 }}>Secured is your usual income plus invoices and wins. Planned is what you've entered for projects. Possible is each opportunity's value multiplied by its chance ({data.forecast.odds_source}: {Math.round(data.forecast.odds.new * 100)}% when new, {Math.round(data.forecast.odds.applied * 100)}% once applied), and doesn't count towards reaching the target. {data.forecast.unconfirmed_values > 0 && `${data.forecast.unconfirmed_values} listed ${data.forecast.unconfirmed_values === 1 ? 'amount' : 'amounts'} may be a maximum, so ${data.forecast.unconfirmed_values === 1 ? "it's" : "they're"} left out until you add what you'd expect. `}It's a guide, not a promise.</p>
    </Card>

    {data.results.decided + data.results.waiting > 0 && <Card kicker="Your applications" title="How they've gone">
      <div className="row" style={{ gap: 26 }}>
        <div><span className="kicker">Won</span><div className="money-figure">{data.results.won}</div></div>
        <div><span className="kicker">Not successful</span><div className="money-figure">{data.results.rejected}</div></div>
        <div><span className="kicker">No reply</span><div className="money-figure">{data.results.no_reply}</div></div>
        <div><span className="kicker">Waiting</span><div className="money-figure">{data.results.waiting}</div></div>
      </div>
    </Card>}

    {!embedded && <PastIncome data={data} onSaved={setData} />}
  </div>;
}

export function PathLine({ onOpen }: { onOpen: () => void }) {
  const { data } = useLoad(() => api<PathData>('/path'));
  if (!data || !data.target_cents) return null;
  const top = data.movers.find(item => !item.needs_value && item.verdict !== 'no');
  return <button className="list-row path-line" onClick={onOpen}>
    <span className="grow"><b>Path to leaving: {PACE[data.pace.status][0].toLowerCase()}</b><span className="sub">{top ? `Next best: ${top.title}` : 'See what would move you closest'}</span></span><ArrowUpRight size={14} /></button>;
}
