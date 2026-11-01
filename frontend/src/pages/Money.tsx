import React, { useEffect, useState } from 'react';
import { Check, Plus } from 'lucide-react';
import { api, del, Invoice, localISODate, Money, money, patch, post, Project, shortDate } from '../lib/api';
import { Card, Empty, Modal, Notice, Progress, Skeleton, useLoad } from '../components/ui';
import LifeProgressPage from '../LifeProgressPage';

type Profile = { current_monthly_income: number | null; creative_monthly_income: number | null; monthly_expenses: number | null; replacement_income_target: number | null; desired_employment_fraction: number | null };

function InvoiceForm({ projects, onClose, onSaved }: { projects: Project[]; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({ project_id: '', title: '', amount: '', issued_on: localISODate(), due_on: '' });
  const [error, setError] = useState('');
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const amount = Number(form.amount.replace(/[$,\s]/g, ''));
    if (!form.project_id || !(amount > 0)) { setError('Choose a project and enter an amount.'); return; }
    try {
      await post('/invoices', { project_id: Number(form.project_id), title: form.title || 'Invoice', amount, issued_on: form.issued_on || null, due_on: form.due_on || null });
      onSaved();
    } catch (e) { setError((e as Error).message); }
  }
  return <Modal title="Track an invoice" kicker="Money owed" onClose={onClose}>
    <form onSubmit={save}><div className="form-grid">
      <label className="span-2">Project<select required value={form.project_id} onChange={e => setForm({ ...form, project_id: e.target.value })}><option value="">Choose a project</option>{projects.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
      <label className="span-2">Description<input value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="e.g. Deposit, final payment" /></label>
      <label>Amount (AUD)<input required inputMode="decimal" value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} placeholder="1500" /></label>
      <label>Sent on<input type="date" value={form.issued_on} onChange={e => setForm({ ...form, issued_on: e.target.value })} /></label>
      <label>Due on<input type="date" value={form.due_on} onChange={e => setForm({ ...form, due_on: e.target.value })} /></label>
    </div>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions"><button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary"><Check size={15} /> Save invoice</button></div></form>
  </Modal>;
}

function Targets({ onSaved }: { onSaved: () => void }) {
  const { data, error } = useLoad(() => api<{ profile: Profile }>('/execution/financial'));
  const [form, setForm] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState('');
  useEffect(() => {
    if (data) setForm({ replacement_income_target: String(data.profile.replacement_income_target ?? ''), monthly_expenses: String(data.profile.monthly_expenses ?? ''), current_monthly_income: String(data.profile.current_monthly_income ?? '') });
  }, [data]);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const body = Object.fromEntries(Object.entries(form).map(([key, value]) => [key, value === '' ? null : Number(value)]));
    try { await patch('/execution/financial', body); setNotice('Saved.'); onSaved(); } catch (e) { setNotice((e as Error).message); }
  }
  return <Card kicker="Your numbers" title="Targets">
    {error && <Notice error>{error}</Notice>}
    <form onSubmit={save} className="stack" style={{ gap: 12 }}>
      <label>Monthly creative income target<input inputMode="decimal" value={form.replacement_income_target ?? ''} onChange={e => setForm({ ...form, replacement_income_target: e.target.value })} placeholder="What would replace your day job?" /></label>
      <label>Monthly living expenses<input inputMode="decimal" value={form.monthly_expenses ?? ''} onChange={e => setForm({ ...form, monthly_expenses: e.target.value })} /></label>
      <label>Current income from other work<input inputMode="decimal" value={form.current_monthly_income ?? ''} onChange={e => setForm({ ...form, current_monthly_income: e.target.value })} /></label>
      <div className="row"><button className="btn">Save targets</button>{notice && <span className="meta">{notice}</span>}</div>
    </form>
    <p className="meta" style={{ marginTop: 10 }}>Only what you enter is used. Starship never reads bank data.</p>
  </Card>;
}

export default function MoneyPage({ projects }: { projects: Project[] }) {
  const summary = useLoad(() => api<Money>('/money/summary'));
  const invoices = useLoad(() => api<Invoice[]>('/invoices'));
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState('');
  const refresh = () => { void summary.reload(); void invoices.reload(); };
  async function markPaid(invoice: Invoice) {
    const receivedOn = window.prompt(`Date the ${money(invoice.amount_cents, 2)} arrived (YYYY-MM-DD)`, localISODate());
    if (!receivedOn) return;
    try { await post(`/invoices/${invoice.id}/paid`, { received_on: receivedOn }); refresh(); } catch (e) { setError((e as Error).message); }
  }
  async function cancel(invoice: Invoice) {
    if (!window.confirm(`Stop tracking “${invoice.title}”?`)) return;
    try { await del(`/invoices/${invoice.id}`); refresh(); } catch (e) { setError((e as Error).message); }
  }
  const data = summary.data;
  const maxMonth = Math.max(1, ...(data?.months || []).map(month => month.received_cents));
  const open = (invoices.data || []).filter(item => item.status === 'sent' || item.status === 'draft');
  const runway = data && data.monthly_expenses_cents ? Math.round((data.three_month_average_cents / data.monthly_expenses_cents) * 100) : null;

  return <div className="stack">
    {(error || summary.error) && <Notice error>{error || summary.error}</Notice>}
    {!data ? <Card><Skeleton lines={4} /></Card> : <div className="grid-2">
      <Card kicker="Received" title="Last 12 months">
        <div className="row" style={{ gap: 26 }}>
          <div><span className="kicker">This month</span><div className="money-figure">{money(data.this_month_cents)}</div></div>
          <div><span className="kicker">3-month average</span><div className="money-figure">{money(data.three_month_average_cents)}</div></div>
        </div>
        <div className="bars" style={{ height: 96 }}>{data.months.map((month, index) => <i key={month.month} className={index === data.months.length - 1 ? 'current' : ''}
          title={`${month.month}: ${money(month.received_cents)}`} style={{ height: `${Math.max(2, (month.received_cents / maxMonth) * 100)}%` }} />)}</div>
        <div className="bars-labels meta">{data.months.map(month => <span key={month.month}>{new Date(`${month.month}-01T12:00:00`).toLocaleDateString(undefined, { month: 'narrow' })}</span>)}</div>
      </Card>
      <Card kicker="Where you stand" title="Against your target">
        {data.target_cents ? <>
          <div className="money-figure">{data.target_progress_percent}%</div>
          <p className="muted" style={{ margin: '4px 0 10px' }}>{money(data.three_month_average_cents)} of {money(data.target_cents)} per month</p>
          <Progress value={data.target_progress_percent || 0} tone="flame" />
        </> : <Empty title="No target set">Add a monthly creative income target below to track progress toward it.</Empty>}
        {runway !== null && <p className="meta" style={{ marginTop: 12 }}>Creative income covers about {runway}% of your monthly expenses.</p>}
        {data.top_projects.length > 0 && <div className="list" style={{ marginTop: 12 }}>{data.top_projects.map(row =>
          <div className="list-row" key={row.project_id}><span className="grow">{row.title}</span><span className="mono">{money(row.received_cents)}</span></div>)}</div>}
      </Card>
    </div>}

    <Card kicker={open.length ? `${money(open.reduce((sum, item) => sum + item.amount_cents, 0))} outstanding` : 'Owed to you'} title="Invoices"
      action={<button className="btn btn-sm" onClick={() => setAdding(true)}><Plus size={14} /> Track invoice</button>}>
      {open.length ? <div className="list">{open.map(invoice => <div className="list-row" key={invoice.id}>
        <span className="grow"><b>{invoice.title}</b><span className="sub">{invoice.project_title}{invoice.due_on ? ` · due ${shortDate(invoice.due_on)}` : ''}</span></span>
        {invoice.overdue_days > 0 && <span className="chip ember">{invoice.overdue_days}d overdue</span>}
        <span className="mono">{money(invoice.amount_cents, 2)}</span>
        <button className="btn btn-sm" onClick={() => markPaid(invoice)}>Mark paid</button>
        <button className="btn btn-quiet btn-sm" onClick={() => cancel(invoice)}>Remove</button>
      </div>)}</div> : <Empty title="Nothing outstanding">Track invoices here and Maya will nudge you when one goes overdue. Marking one paid logs the income automatically.</Empty>}
    </Card>

    <div className="grid-2" style={{ alignItems: 'start' }}>
      <Targets onSaved={refresh} />
      <Card kicker="Paid invoices" title="Recently settled">
        {(invoices.data || []).filter(item => item.status === 'paid').slice(0, 6).map(invoice => <div className="list-row" key={invoice.id}>
          <span className="grow">{invoice.title}<span className="sub">{invoice.project_title}</span></span><span className="mono">{money(invoice.amount_cents, 2)}</span></div>)}
        {!(invoices.data || []).some(item => item.status === 'paid') && <Empty title="None yet" />}
      </Card>
    </div>

    <Card kicker="Ledger" title="Money received"><LifeProgressPage request={api} projects={projects} /></Card>
    {adding && <InvoiceForm projects={projects} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); refresh(); }} />}
  </div>;
}
