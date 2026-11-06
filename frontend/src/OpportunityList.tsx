import React, { useMemo, useState } from 'react';
import { Check, ClipboardCopy, Sparkles } from 'lucide-react';
import { Empty, Modal, Notice } from './components/ui';
import { Request, shortDate } from './lib/api';

export type Item = {
  id: number; title: string; opportunity_type: string; deadline: string | null; event_date: string | null; pipeline_stage: string; opportunity_fit_score: number | null; fit_score: number | null;
  closed_reason?: string; revisit_on?: string | null; outcome_note?: string; outcome_value_cents?: number | null; application_pack?: string; updated_at?: string; organisation?: string; compensation?: string;
};
export type TimeCheck = { verdict: 'fits' | 'tight' | 'no' | 'unknown' | 'open'; needed: number | null; free: number | null };

const VIEWS = [['decide', 'To decide'], ['drafting', 'Drafting'], ['waiting', 'Waiting to hear'], ['closed', 'Closed'], ['all', 'All']] as const;
type View = typeof VIEWS[number][0];
const GROUPS: [string, RegExp][] = [['Grants', /grant|fund|fellow|bursar|residenc/i], ['Jams & competitions', /jam|compet|contest|award/i], ['Paid work', /job|freelance|contract|gig|commission/i],
  ['Learning', /develop|course|skill|training|workshop|mentor|program/i], ['Events', /event|festival|showcase|market|conference/i], ['Publicity', /press|marketing|interview|outreach|podcast/i]];
const CLOSED_LABELS: Record<string, string> = { deadline_passed: 'Deadline passed', not_available: "Couldn't make it", won: 'Won', rejected: 'Not successful', no_reply: 'No reply', withdrawn: 'Withdrawn' };
const REASONS = ['Too busy', 'Not enough time to apply', 'Not right now'];
const normal = (title: string) => title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

export const kindGroup = (type: string) => GROUPS.find(([, pattern]) => pattern.test(type))?.[0] || 'Other';

function daysUntil(value: string) {
  const [year, month, day] = value.slice(0, 10).split('-').map(Number);
  const now = new Date();
  return Math.round((Date.UTC(year, month - 1, day) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
}
function closing(item: Item) {
  if (!item.deadline) return 'No closing date';
  const days = daysUntil(item.deadline);
  return days < 0 ? `Closed ${shortDate(item.deadline)}` : days === 0 ? 'Closes today' : days === 1 ? 'Closes tomorrow' : days < 15 ? `Closes in ${days} days` : `Closes ${shortDate(item.deadline)}`;
}
function TimeChip({ check }: { check?: TimeCheck }) {
  if (!check || check.verdict === 'open' || check.verdict === 'unknown') return null;
  const hint = `About ${check.needed}h needed, about ${check.free}h free before it closes`;
  return check.verdict === 'fits' ? <span className="chip teal" title={hint}>Fits</span> : check.verdict === 'tight' ? <span className="chip gold" title={hint}>Tight</span> : <span className="chip ember" title={hint}>Not enough time</span>;
}

function NotThisTime({ item, request, onClose, onDone }: { item: Item; request: Request; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState(REASONS[0]);
  const [revisit, setRevisit] = useState('');
  const [error, setError] = useState('');
  const after = (months: number) => { const day = new Date(); day.setMonth(day.getMonth() + months); return day.toISOString().slice(0, 10); };
  async function save() {
    try { await request(`/opportunities/${item.id}/not-this-time`, { method: 'POST', body: JSON.stringify({ reason, revisit_on: revisit || null }) }); onDone(); }
    catch (e) { setError((e as Error).message); }
  }
  return <Modal title={item.title} kicker="Not this time" onClose={onClose}>
    <p className="muted">It moves out of the way, and doesn't count against opportunities like it. If Starship spots a new round, it comes back.</p>
    <div className="seg" style={{ margin: '14px 0', flexWrap: 'wrap' }}>{REASONS.map(value => <button key={value} className={reason === value ? 'is-active' : ''} onClick={() => setReason(value)}>{value}</button>)}</div>
    <label>Remind me<select value={revisit} onChange={e => setRevisit(e.target.value)}><option value="">Only if a new round appears</option><option value={after(3)}>In 3 months</option><option value={after(6)}>In 6 months</option><option value={after(12)}>In a year</option></select></label>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions"><button className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary" onClick={save}><Check size={15} /> Set aside</button></div>
  </Modal>;
}

export function OutcomeDialog({ item, request, onClose, onDone }: { item: Item; request: Request; onClose: () => void; onDone: (won: boolean) => void }) {
  const [outcome, setOutcome] = useState('won');
  const [value, setValue] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  async function save() {
    try {
      await request(`/opportunities/${item.id}/outcome`, { method: 'POST', body: JSON.stringify({ outcome, note, value: outcome === 'won' && value ? Number(value.replace(/[$,\s]/g, '')) : null }) });
      onDone(outcome === 'won');
    } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={item.title} kicker="How did it go?" onClose={onClose}>
    <div className="seg" style={{ flexWrap: 'wrap', marginBottom: 14 }}>{[['won', 'We got it'], ['rejected', 'Not successful'], ['no_reply', 'No reply'], ['withdrawn', 'I withdrew']].map(([key, label]) => <button key={key} className={outcome === key ? 'is-active' : ''} onClick={() => setOutcome(key)}>{label}</button>)}</div>
    <div className="stack" style={{ gap: 12 }}>
      {outcome === 'won' && <label>What it's worth (AUD)<input inputMode="decimal" value={value} onChange={e => setValue(e.target.value)} placeholder="Counted in your forecast" /></label>}
      <label>Anything to remember<textarea rows={2} value={note} onChange={e => setNote(e.target.value)} placeholder={outcome === 'rejected' ? 'Any feedback they gave' : ''} /></label>
    </div>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions"><button className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary" onClick={save}><Check size={15} /> Save</button></div>
  </Modal>;
}

export default function OpportunityList({ initialView = '', items, checks, request, onOpen, onStage, onChanged }: {
  initialView?: string; items: Item[]; checks: Record<number, TimeCheck>; request: Request; onOpen: (item: Item) => void; onStage: (item: Item, stage: string) => void; onChanged: (message?: string) => void;
}) {
  const [view, setView] = useState<View>(VIEWS.some(([id]) => id === initialView) ? initialView as View : 'decide');
  const [group, setGroup] = useState('All');
  const [canMake, setCanMake] = useState(false);
  const [query, setQuery] = useState('');
  const [setAside, setSetAside] = useState<Item | null>(null);
  const [asking, setAsking] = useState<Item | null>(null);
  const counts = useMemo(() => ({
    decide: items.filter(item => ['new', 'interested'].includes(item.pipeline_stage)).length, drafting: items.filter(item => item.pipeline_stage === 'drafting').length,
    waiting: items.filter(item => ['applied', 'follow_up'].includes(item.pipeline_stage)).length, closed: items.filter(item => ['closed', 'declined', 'archived'].includes(item.pipeline_stage)).length, all: items.length,
  }), [items]);
  const twins = useMemo(() => {
    const seen = new Map<string, Item[]>();
    for (const item of items) if (!['closed', 'declined', 'archived'].includes(item.pipeline_stage)) seen.set(normal(item.title), [...(seen.get(normal(item.title)) || []), item]);
    return seen;
  }, [items]);
  const inView = items.filter(item => view === 'all' || (view === 'decide' && ['new', 'interested'].includes(item.pipeline_stage)) || (view === 'drafting' && item.pipeline_stage === 'drafting')
    || (view === 'waiting' && ['applied', 'follow_up'].includes(item.pipeline_stage)) || (view === 'closed' && ['closed', 'declined', 'archived'].includes(item.pipeline_stage)));
  const groups = ['All', ...new Set(inView.map(item => kindGroup(item.opportunity_type)))];
  const chosenGroup = groups.includes(group) ? group : 'All';
  const shown = inView.filter(item => (chosenGroup === 'All' || kindGroup(item.opportunity_type) === chosenGroup) && (!canMake || checks[item.id]?.verdict !== 'no')
    && (!query || `${item.title} ${item.organisation || ''}`.toLowerCase().includes(query.toLowerCase())))
    .sort((a, b) => (a.deadline || '9999').localeCompare(b.deadline || '9999') || (b.opportunity_fit_score ?? -1) - (a.opportunity_fit_score ?? -1));
  async function merge(item: Item, other: Item) {
    if (!window.confirm(`Merge the two records of “${item.title}” into one? Anything you've written on either is kept.`)) return;
    try { await request(`/opportunities/${item.id}/merge`, { method: 'POST', body: JSON.stringify({ other_id: other.id }) }); onChanged('Merged into one record.'); } catch (e) { onChanged((e as Error).message); }
  }
  async function reopen(item: Item) {
    try { await request(`/opportunities/${item.id}/reopen`, { method: 'POST' }); onChanged(`Reopened ${item.title}.`); } catch (e) { onChanged((e as Error).message); }
  }
  return <section className="panel opportunity-list">
    <div className="filter-row">
      <div className="seg">{VIEWS.map(([value, label]) => <button key={value} className={view === value ? 'is-active' : ''} onClick={() => setView(value)}>{label} <small>{counts[value]}</small></button>)}</div>
      <input className="search-input" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search" aria-label="Search opportunities" />
    </div>
    <div className="filter-row opportunity-chips">
      {groups.map(name => <button key={name} className={'filter-chip' + (chosenGroup === name ? ' is-active' : '')} onClick={() => setGroup(name)}>{name}</button>)}
      {['decide', 'drafting', 'all'].includes(view) && <label className="check-label"><input type="checkbox" checked={canMake} onChange={e => setCanMake(e.target.checked)} /> Only what I have time for</label>}
    </div>
    {shown.length ? <div className="list">{shown.map(item => {
      const twin = twins.get(normal(item.title))?.find(other => other.id !== item.id);
      const closed = ['closed', 'declined', 'archived'].includes(item.pipeline_stage);
      const applying = ['new', 'interested', 'drafting'].includes(item.pipeline_stage);
      const fit = item.opportunity_fit_score ?? (item.fit_score != null ? item.fit_score * 20 : null);
      return <article className="opportunity-row" key={item.id}>
        <button className="opportunity-row-main" onClick={() => onOpen(item)}>
          <b>{item.title}</b>
          <span className="sub">{[kindGroup(item.opportunity_type), closed ? (CLOSED_LABELS[item.closed_reason || ''] || 'Closed') : closing(item), fit != null ? `Fit ${fit}` : '', item.revisit_on ? `Back ${shortDate(item.revisit_on)}` : ''].filter(Boolean).join(' · ')}</span>
          {checks[item.id]?.verdict === 'no' && applying && <span className="sub">About {checks[item.id].needed}h needed, about {checks[item.id].free}h free before it closes</span>}
          {item.application_pack && applying && <span className="sub pack-flag"><ClipboardCopy size={12} /> Application started</span>}
        </button>
        <div className="opportunity-row-actions">
          {applying && <TimeChip check={checks[item.id]} />}
          {twin && <button className="btn btn-quiet btn-sm" onClick={() => void merge(item, twin)}>Merge duplicate</button>}
          {item.pipeline_stage === 'new' && <button className="btn btn-sm" onClick={() => onStage(item, 'interested')}>Interested</button>}
          {applying && <button className="btn btn-sm" onClick={() => onOpen(item)}><Sparkles size={13} /> {item.application_pack ? 'Continue' : 'Apply'}</button>}
          {applying && <button className="btn btn-quiet btn-sm" onClick={() => setSetAside(item)}>Not this time</button>}
          {['applied', 'follow_up'].includes(item.pipeline_stage) && <button className="btn btn-sm" onClick={() => setAsking(item)}>How did it go?</button>}
          {closed && <button className="btn btn-quiet btn-sm" onClick={() => void reopen(item)}>Reopen</button>}
        </div>
      </article>;
    })}</div> : <Empty title={view === 'decide' ? 'Nothing to decide' : 'Nothing here'}>{canMake || chosenGroup !== 'All' || query ? 'Try clearing a filter.' : 'New leads and anything you mark Interested appear under To decide.'}</Empty>}
    {setAside && <NotThisTime item={setAside} request={request} onClose={() => setSetAside(null)} onDone={() => { setSetAside(null); onChanged(`Set aside: ${setAside.title}.`); }} />}
    {asking && <OutcomeDialog item={asking} request={request} onClose={() => setAsking(null)} onDone={won => { setAsking(null); onChanged(won ? 'Congratulations! Add it to your Credits when the work is done.' : 'Saved. This helps Starship learn what works.'); }} />}
  </section>;
}
