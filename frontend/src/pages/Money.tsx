import React, { useEffect, useState } from 'react';
import { Check, ChevronRight, Plus, Settings2, Trash2, Wallet } from 'lucide-react';
import { api, del, Invoice, localISODate, money, patch, post, Project, shortDate } from '../lib/api';
import { Card, Empty, Modal, Notice, Progress, Skeleton, Tabs, useLoad } from '../components/ui';
import PathPage, { PastIncome, PathData } from '../PathPage';
import LifeProgressPage from '../LifeProgressPage';
import { CountUp } from './Today';

type Receipt = { id: number; quest_id: number; quest_title: string; amount_cents: number; received_on: string; kind: string; kind_label: string; note: string };
type MonthRow = { month: string; total_cents: number; logged_cents: number; entered_cents: number; receipts: Receipt[] };
type QuestRow = { id: number; title: string; inside: string; quest_type: string; status: string; year_cents: number; own_cents: number;
  target: { cents: number; monthly: boolean; towards_cents: number; percent: number } | null };
type Tally = { total_cents: number; this_month_cents: number; average_cents: number; months: MonthRow[]; by_quest: QuestRow[];
  by_kind: { kind: string; label: string; cents: number }[]; owed: { cents: number; count: number; overdue_cents: number }; payments: number };
type Profile = { current_monthly_income: number | null; monthly_expenses: number | null };
type View = 'month' | 'quest' | 'kind';

const monthLabel = (month: string, style: 'short' | 'long' | 'narrow' = 'long') =>
  new Date(`${month}-15T12:00:00`).toLocaleDateString(undefined, style === 'long' ? { month: 'long', year: 'numeric' } : { month: style });
const RECEIPT_KINDS: Record<string, string> = { payment: 'Payment', deposit: 'Deposit', milestone: 'Milestone', royalty: 'Royalty', product_sale: 'Product sales', other: 'Other' };

function ReceiptRows({ rows, onRemove }: { rows: Receipt[]; onRemove: (row: Receipt) => void }) {
  return <div className="list money-receipts">{rows.map(row => <div className="list-row" key={row.id}>
    <span className="grow"><b>{row.quest_title}</b><span className="sub">{shortDate(row.received_on)} · {row.kind_label}{row.note ? ` · ${row.note}` : ''}</span></span>
    <span className="mono">{money(row.amount_cents, 2)}</span>
    <button className="icon-button" aria-label={`Remove ${money(row.amount_cents, 2)} from ${row.quest_title}`} onClick={() => onRemove(row)}><Trash2 size={14} /></button>
  </div>)}</div>;
}

function LogMoney({ projects, onClose, onSaved }: { projects: Project[]; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({ project_id: '', amount: '', received_on: localISODate(), receipt_type: 'payment', note: '' });
  const [error, setError] = useState('');
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const amount = Number(form.amount.replace(/[$,\s]/g, ''));
    if (!form.project_id || !(amount > 0)) { setError('Choose the quest it came from and enter an amount.'); return; }
    try { await post('/execution/income', { ...form, project_id: Number(form.project_id), amount }); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title="Log money that came in" kicker="Money in" onClose={onClose}>
    <form onSubmit={save}><div className="form-grid">
      <label className="span-2">Quest<select required value={form.project_id} onChange={e => setForm({ ...form, project_id: e.target.value })}><option value="">Which quest was it for?</option>{projects.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
      <label>Amount (AUD)<input required inputMode="decimal" autoFocus value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} placeholder="750" /></label>
      <label>Arrived on<input type="date" value={form.received_on} onChange={e => setForm({ ...form, received_on: e.target.value })} /></label>
      <label>Kind<select value={form.receipt_type} onChange={e => setForm({ ...form, receipt_type: e.target.value })}>{Object.entries(RECEIPT_KINDS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>Note<input value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} placeholder="First milestone" /></label>
    </div>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions"><button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary"><Check size={15} /> Log it</button></div></form>
  </Modal>;
}

function InvoiceForm({ projects, onClose, onSaved }: { projects: Project[]; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({ project_id: '', title: '', amount: '', issued_on: localISODate(), due_on: '' });
  const [error, setError] = useState('');
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const amount = Number(form.amount.replace(/[$,\s]/g, ''));
    if (!form.project_id || !(amount > 0)) { setError('Choose a quest and enter an amount.'); return; }
    try {
      await post('/invoices', { project_id: Number(form.project_id), title: form.title || 'Invoice', amount, issued_on: form.issued_on || null, due_on: form.due_on || null });
      onSaved();
    } catch (e) { setError((e as Error).message); }
  }
  return <Modal title="Track an invoice" kicker="Money owed" onClose={onClose}>
    <form onSubmit={save}><div className="form-grid">
      <label className="span-2">Quest<select required value={form.project_id} onChange={e => setForm({ ...form, project_id: e.target.value })}><option value="">Choose a quest</option>{projects.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
      <label className="span-2">Description<input value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="e.g. Deposit, final payment" /></label>
      <label>Amount (AUD)<input required inputMode="decimal" value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} placeholder="1500" /></label>
      <label>Sent on<input type="date" value={form.issued_on} onChange={e => setForm({ ...form, issued_on: e.target.value })} /></label>
      <label>Due on<input type="date" value={form.due_on} onChange={e => setForm({ ...form, due_on: e.target.value })} /></label>
    </div>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions"><button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary"><Check size={15} /> Save invoice</button></div></form>
  </Modal>;
}

/** Every money setting in one place: the target, when you'd like to leave, expenses, and months from before Starship. */
function MoneySettings({ onSaved }: { onSaved: () => void }) {
  const path = useLoad(() => api<PathData>('/path'));
  const financial = useLoad(() => api<{ profile: Profile }>('/execution/financial'));
  const [form, setForm] = useState({ target: '', leave_by: '', share: '', expenses: '', other: '' });
  const [notice, setNotice] = useState('');
  useEffect(() => {
    if (!path.data || !financial.data) return;
    const p = path.data, f = financial.data.profile;
    setForm({ target: p.target_cents ? String(p.target_cents / 100) : '', leave_by: p.leave_by || '', share: p.first_step ? String(Math.round(p.first_step.fraction * 100)) : '',
      expenses: f.monthly_expenses != null ? String(f.monthly_expenses) : '', other: f.current_monthly_income != null ? String(f.current_monthly_income) : '' });
  }, [path.data, financial.data]);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const number = (value: string) => value.trim() === '' ? null : Number(value.replace(/[$,\s]/g, ''));
    try {
      await patch('/path', { target: number(form.target), leave_by: form.leave_by || null, first_step_fraction: form.share ? Number(form.share) / 100 : null });
      await patch('/execution/financial', { monthly_expenses: number(form.expenses), current_monthly_income: number(form.other) });
      setNotice('Saved.'); onSaved(); void path.reload();
    } catch (e) { setNotice((e as Error).message); }
  }
  if (!path.data || !financial.data) return <Skeleton lines={4} />;
  return <div className="stack">
    <form onSubmit={save} className="form-grid">
      <label>Creative income you need each month<input inputMode="decimal" value={form.target} onChange={e => setForm({ ...form, target: e.target.value })} placeholder="6000" /></label>
      <label>When you'd like to leave the day job<input type="date" value={form.leave_by} onChange={e => setForm({ ...form, leave_by: e.target.value })} /></label>
      <label>First step: cut the day job to this % of your hours<input inputMode="numeric" value={form.share} onChange={e => setForm({ ...form, share: e.target.value })} placeholder="60" /></label>
      <label>Monthly living expenses<input inputMode="decimal" value={form.expenses} onChange={e => setForm({ ...form, expenses: e.target.value })} /></label>
      <label>Income from other work, each month<input inputMode="decimal" value={form.other} onChange={e => setForm({ ...form, other: e.target.value })} /></label>
      <div className="row span-2"><button className="btn"><Check size={14} /> Save</button>{notice && <span className="meta">{notice}</span>}</div>
    </form>
    <p className="meta">Quests can have their own money targets too: Edit quest → Money target. Only what you enter is used; Starship never reads bank data.</p>
    <PastIncome data={path.data} onSaved={() => { void path.reload(); onSaved(); }} />
  </div>;
}

export default function MoneyPage({ projects, onOpenProject, onOpenOpportunities }: { projects: Project[]; onOpenProject: (id: number) => void; onOpenOpportunities: () => void }) {
  const tally = useLoad(() => api<Tally>('/money/tally'));
  const invoices = useLoad(() => api<Invoice[]>('/invoices'));
  const [view, setView] = useState<View>('month');
  const [month, setMonth] = useState<string | null>(null);
  const [quest, setQuest] = useState<number | null>(null);
  const [logging, setLogging] = useState(false);
  const [invoicing, setInvoicing] = useState(false);
  const [error, setError] = useState('');
  const [pathKey, setPathKey] = useState(0);
  const refresh = () => { void tally.reload(); void invoices.reload(); setPathKey(key => key + 1); };

  async function markPaid(invoice: Invoice) {
    const receivedOn = window.prompt(`Date the ${money(invoice.amount_cents, 2)} arrived (YYYY-MM-DD)`, localISODate());
    if (!receivedOn) return;
    try { await post(`/invoices/${invoice.id}/paid`, { received_on: receivedOn }); refresh(); } catch (e) { setError((e as Error).message); }
  }
  async function cancel(invoice: Invoice) {
    if (!window.confirm(`Stop tracking “${invoice.title}”?`)) return;
    try { await del(`/invoices/${invoice.id}`); refresh(); } catch (e) { setError((e as Error).message); }
  }
  async function removeReceipt(row: Receipt) {
    if (!window.confirm(`Remove the ${money(row.amount_cents, 2)} from ${row.quest_title}?`)) return;
    try { await api(`/execution/income/${row.id}`, { method: 'DELETE' }); refresh(); } catch (e) { setError((e as Error).message); }
  }

  const data = tally.data;
  if (!data) return <div className="stack">{tally.error ? <Notice error>{tally.error}</Notice> : <Card><Skeleton lines={5} /></Card>}</div>;
  const biggest = Math.max(1, ...data.months.map(row => row.total_cents));
  const chosenMonth = data.months.find(row => row.month === month) || [...data.months].reverse().find(row => row.total_cents > 0) || data.months[data.months.length - 1];
  const chosenQuest = data.by_quest.find(row => row.id === quest) || null;
  const questReceipts = chosenQuest ? data.months.flatMap(row => row.receipts).filter(row => row.quest_id === chosenQuest.id || data.by_quest.some(q => q.id === row.quest_id && q.inside.includes(chosenQuest.title))) : [];
  const biggestQuest = Math.max(1, ...data.by_quest.map(row => row.year_cents));
  const biggestKind = Math.max(1, ...data.by_kind.map(row => row.cents));
  const open = (invoices.data || []).filter(item => item.status === 'sent' || item.status === 'draft');

  return <div className="stack money-page">
    {error && <Notice error>{error}</Notice>}

    <section className="money-hero">
      <span className="kicker">Earned · last 12 months</span>
      <div className="money-hero-figure"><CountUp cents={data.total_cents} /></div>
      <p className="meta">{money(data.this_month_cents)} this month · {money(data.average_cents)} a month across the year{data.owed.count ? ` · ${money(data.owed.cents)} owed to you` : ''}</p>
      <div className="money-hero-bars" role="group" aria-label="Money in by month. Tap a month to see what came in.">
        {data.months.map(row => <button key={row.month} className={'money-bar' + (row.month === chosenMonth.month && view === 'month' ? ' is-chosen' : '')}
          aria-label={`${monthLabel(row.month)}: ${money(row.total_cents)}`} onClick={() => { setView('month'); setMonth(row.month); }}>
          <i style={{ height: `${Math.max(3, (row.total_cents / biggest) * 100)}%` }} />
          <small>{monthLabel(row.month, 'narrow')}</small>
        </button>)}
      </div>
      <div className="row money-hero-actions">
        <button className="btn btn-primary btn-lg" onClick={() => setLogging(true)}><Plus size={16} /> Log money in</button>
        <button className="btn" onClick={() => setInvoicing(true)}><Plus size={15} /> Track an invoice</button>
      </div>
    </section>

    <Card kicker="Break it down" title={view === 'month' ? monthLabel(chosenMonth.month) : view === 'quest' ? (chosenQuest ? chosenQuest.title : 'By quest') : 'By kind of payment'}
      action={<Tabs<View> value={view} onChange={value => { setView(value); setQuest(null); }}
        options={[{ value: 'month', label: 'Month' }, { value: 'quest', label: 'Quest' }, { value: 'kind', label: 'Kind' }]} />}>
      {view === 'month' && <>
        <p className="money-sum">{money(chosenMonth.total_cents)}<span className="meta"> in {monthLabel(chosenMonth.month, 'short')}</span></p>
        {chosenMonth.receipts.length > 0 && <ReceiptRows rows={chosenMonth.receipts} onRemove={removeReceipt} />}
        {chosenMonth.entered_cents > 0 && <div className="list-row"><span className="grow"><b>Entered as a total</b><span className="sub">From before Starship tracked payments. Change it under Money settings.</span></span><span className="mono">{money(chosenMonth.entered_cents, 2)}</span></div>}
        {!chosenMonth.total_cents && <Empty title="Nothing logged this month">{data.payments ? 'Tap another month above.' : 'Log each payment as it arrives, or enter rough totals for past months under Money settings below.'}</Empty>}
      </>}
      {view === 'quest' && (chosenQuest ? <>
        <button className="btn btn-quiet btn-sm" onClick={() => setQuest(null)}>← All quests</button>
        <p className="money-sum">{money(chosenQuest.year_cents)}<span className="meta"> in the last 12 months{chosenQuest.inside ? ` · inside ${chosenQuest.inside}` : ''}</span></p>
        {chosenQuest.target && <div className="money-target"><Progress value={chosenQuest.target.percent} tone="flame" /><span className="meta">{money(chosenQuest.target.towards_cents)} of {money(chosenQuest.target.cents)} {chosenQuest.target.monthly ? 'this month' : 'target'}</span></div>}
        {questReceipts.length ? <ReceiptRows rows={questReceipts} onRemove={removeReceipt} /> : <Empty title="No payments yet" />}
        <button className="btn btn-sm" onClick={() => onOpenProject(chosenQuest.id)}>Open quest <ChevronRight size={14} /></button>
      </> : data.by_quest.length ? <div className="list">{data.by_quest.map(row => <button key={row.id} className="list-row money-quest-row" onClick={() => setQuest(row.id)}>
        <span className="grow"><b>{row.title}</b>{row.inside && <span className="sub">Inside {row.inside}</span>}
          <span className="money-meter"><i style={{ width: `${(row.year_cents / biggestQuest) * 100}%` }} /></span>
          {row.target && <span className="sub">{row.target.percent}% of {money(row.target.cents)} {row.target.monthly ? 'this month' : 'target'}</span>}</span>
        <span className="mono">{money(row.year_cents)}</span><ChevronRight size={14} />
      </button>)}</div> : <Empty title="No quest has earned yet">When you log money in, you choose the quest it came from, and it adds up here, rolled up into the quests above it.</Empty>)}
      {view === 'kind' && (data.by_kind.length ? <div className="list">{data.by_kind.map(row => <div key={row.kind} className="list-row">
        <span className="grow"><b>{row.label}</b><span className="money-meter"><i style={{ width: `${(row.cents / biggestKind) * 100}%` }} /></span></span><span className="mono">{money(row.cents)}</span>
      </div>)}</div> : <Empty title="Nothing logged yet" />)}
    </Card>

    <Card kicker={open.length ? `${money(open.reduce((sum, item) => sum + item.amount_cents, 0))} outstanding` : 'Owed to you'} title="Invoices"
      action={<button className="btn btn-sm" onClick={() => setInvoicing(true)}><Plus size={14} /> Track invoice</button>}>
      {open.length ? <div className="list">{open.map(invoice => <div className="list-row" key={invoice.id}>
        <span className="grow"><b>{invoice.title}</b><span className="sub">{invoice.project_title}{invoice.due_on ? ` · due ${shortDate(invoice.due_on)}` : ''}</span></span>
        {invoice.overdue_days > 0 && <span className="chip ember">{invoice.overdue_days}d overdue</span>}
        <span className="mono">{money(invoice.amount_cents, 2)}</span>
        <button className="btn btn-sm" onClick={() => markPaid(invoice)}>Mark paid</button>
        <button className="btn btn-quiet btn-sm" onClick={() => cancel(invoice)}>Remove</button>
      </div>)}</div> : <Empty title="Nothing outstanding">Track invoices here and Maya will nudge you when one goes overdue. Marking one paid logs the money in.</Empty>}
    </Card>

    <section className="money-ahead">
      <h2 className="money-section-title">Looking ahead</h2>
      <PathPage key={pathKey} embedded onOpenProject={onOpenProject} onOpenOpportunities={onOpenOpportunities} onOpenMoney={() => window.scrollTo({ top: 0, behavior: 'smooth' })} />
    </section>

    <details className="card money-more"><summary><Settings2 size={15} /> Money settings</summary><MoneySettings onSaved={refresh} /></details>
    <details className="card money-more"><summary><Wallet size={15} /> Every payment, with filters</summary><LifeProgressPage request={api} projects={projects} /></details>

    {logging && <LogMoney projects={projects} onClose={() => setLogging(false)} onSaved={() => { setLogging(false); refresh(); }} />}
    {invoicing && <InvoiceForm projects={projects} onClose={() => setInvoicing(false)} onSaved={() => { setInvoicing(false); refresh(); }} />}
  </div>;
}
