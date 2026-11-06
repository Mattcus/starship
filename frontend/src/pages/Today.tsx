import React, { useState } from 'react';
import { ArrowUpRight, CalendarDays, Check, CircleAlert, ListChecks, MessagesSquare, Plus, Sparkles, Target, Wand2 } from 'lucide-react';
import { api, Commitment, Crew, dayLabel, money, post, patch, priorityLabel, shortDate, StepItem, TodayData, timeAgo } from '../lib/api';
import { Avatar, Card, Empty, Notice, PageHead, Progress, Skeleton, useLoad } from '../components/ui';
import { PathLine } from '../PathPage';
import Checklist from '../Checklist';

type Nav = {
  openProject: (id: number) => void;
  openChat: (memberId?: number | null) => void;
  go: (section: 'Work' | 'Opportunities' | 'Inbox' | 'Settings', tab?: string) => void;
};

const KIND_ICON: Record<string, React.ReactNode> = {
  task: <ListChecks size={15} />, calendar: <CalendarDays size={15} />, booked: <CalendarDays size={15} />, opportunity: <Sparkles size={15} />,
  deadline: <CircleAlert size={15} />, opportunity_deadline: <Sparkles size={15} />,
};

function greeting(date = new Date()) {
  const hour = date.getHours();
  return hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
}

export default function Today({ crew, nav, onChanged }: { crew: Crew[]; nav: Nav; onChanged: () => void }) {
  const { data, error, loading, reload, setData } = useLoad(() => api<TodayData>('/today'));
  const [draft, setDraft] = useState('');
  const [plan, setPlan] = useState('');
  const [planning, setPlanning] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState('');

  const openStep = (item: StepItem | null) => {
    if (!item) return;
    if (item.project_id) nav.openProject(item.project_id);
    else if (item.kind === 'calendar') nav.go('Work', 'calendar');
    else if (item.kind.startsWith('opportunity')) nav.go('Opportunities');
  };

  async function commit(title: string, projectId?: number) {
    if (!title.trim()) return;
    setBusy(true); setActionError('');
    try { await post<Commitment>('/commitments', { title: title.trim(), project_id: projectId ?? null }); setDraft(''); await reload(); onChanged(); }
    catch (e) { setActionError((e as Error).message); } finally { setBusy(false); }
  }
  async function sharePlan(event: React.FormEvent) {
    event.preventDefault();
    if (!plan.trim()) return;
    setPlanning(true); setActionError('');
    try { await post('/team-chat', { content: plan.trim(), mode: 'crew' }); setPlan(''); onChanged(); nav.openChat(null); }
    catch (e) { setActionError((e as Error).message); } finally { setPlanning(false); }
  }
  async function setStatus(item: Commitment, status: string) {
    if (!data) return;
    setData({ ...data, commitments: data.commitments.map(row => row.id === item.id ? { ...row, status } : row) });
    try { await patch(`/commitments/${item.id}`, { status }); onChanged(); } catch (e) { setActionError((e as Error).message); await reload(); }
  }

  const now = new Date();
  const kicker = now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  if (loading && !data) return <><PageHead kicker={kicker} title={`${greeting(now)}, Marcus`} /><div className="today-grid"><Card><Skeleton lines={4} /></Card><Card><Skeleton /></Card></div></>;
  if (!data) return <><PageHead kicker={kicker} title={`${greeting(now)}, Marcus`} /><Notice error>{error || 'Today could not load.'}</Notice></>;

  const { steps } = data;
  const focus = steps.work_suggestion || steps.immediate_next;
  const todays = data.commitments.filter(item => item.for_date === data.date);
  const carried = data.commitments.filter(item => item.for_date !== data.date);
  const freeTime = steps.available_work_minutes_today;
  const decisions = steps.finish_lines.filter(item => !item.complete).slice(0, 3);
  const notes = data.briefing.crew_notes || [];
  const months = data.money.months.slice(-6);
  const maxMonth = Math.max(1, ...months.map(month => month.received_cents));

  return <>
    <PageHead kicker={kicker} title={`${greeting(now)}, Marcus`} intro={data.briefing.summary || 'A clear deck makes room for good work.'}>
      <button className="btn" onClick={() => nav.openChat(null)}><MessagesSquare size={15} /> Talk to the crew</button>
      <button className="btn" onClick={() => nav.go('Work', 'plan')}><Wand2 size={15} /> Plan my week</button>
    </PageHead>
    {(error || actionError) && <Notice error>{actionError || error}</Notice>}
    <div className="today-grid">
      <div className="stack">
        <section className="card now-card diagonal-accent">
          <span className="kicker">Next action</span>
          {focus ? <>
            <div className="now-title">{focus.title}</div>
            <div className="now-detail">{focus.detail}</div>
            <div className="row" style={{ marginTop: 14 }}>
              <button className="btn btn-primary" disabled={busy || todays.some(item => item.title === focus.title)}
                onClick={() => commit(focus.title, focus.project_id)}><Check size={15} /> {todays.some(item => item.title === focus.title) ? 'Committed for today' : 'Commit to this today'}</button>
              {focus.project_id && <button className="btn btn-ghost" onClick={() => openStep(focus)}>Open project <ArrowUpRight size={14} /></button>}
            </div>
          </> : <div className="now-title">Nothing is waiting on you. Pick something you'd love to move forward.</div>}
          <div className="now-stats">
            <div><span className="kicker">Free time today</span><b>{freeTime === null ? '—' : `${Math.floor(freeTime / 60)}h ${freeTime % 60}m`}</b>
              <span className="meta">{steps.calendar_fresh ? 'from synced calendar' : 'calendar not synced'}</span></div>
            {steps.immediate_next && steps.immediate_next !== focus && <div><span className="kicker">Coming up</span><b style={{ fontSize: 15 }}>{steps.immediate_next.title}</b><span className="meta">{steps.immediate_next.detail}</span></div>}
            {data.counts.approvals_pending > 0 && <div><span className="kicker">Waiting on you</span><b>{data.counts.approvals_pending}</b><span className="meta">approvals</span></div>}
          </div>
        </section>

        <Card kicker="Priorities" title="What matters now">
          {steps.items.length ? <div className="list">{steps.items.map((item, index) =>
            <button key={`${item.kind}-${item.title}-${index}`} className="list-row priority-row" onClick={() => openStep(item)}>
              <span className="rank">{String(index + 1).padStart(2, '0')}</span><span className="kind-icon">{KIND_ICON[item.kind] || <ListChecks size={15} />}</span>
              <span className="grow"><b>{item.title}</b><span className="sub">{item.detail}</span></span>
              {item.date && <span className="meta">{dayLabel(item.date)}</span>}
            </button>)}</div>
            : <Empty title="Nothing urgent">Closing dates, project tasks and events you've marked important appear here.</Empty>}
        </Card>

        <Checklist nav={nav} />

        <Card kicker="In motion" title="Active projects" action={<button className="btn btn-quiet btn-sm" onClick={() => nav.go('Work', 'projects')}>All projects</button>}>
          {data.projects.length ? <div className="list">{data.projects.map(project =>
            <button key={project.id} className="list-row" onClick={() => nav.openProject(project.id)}>
              <span className="grow"><b>{project.title}</b>
                <span className="sub">{project.next_task ? `Next: ${project.next_task.title}` : 'No open tasks — decide the next step'}{project.goal ? ` · ${project.goal}` : ''}</span>
                <span style={{ display: 'block', marginTop: 8 }}><Progress value={project.progress} /></span></span>
              <span className="stack" style={{ gap: 4, justifyItems: 'end' }}>
                {project.status === 'blocked' ? <span className="chip ember">Blocked</span> : <span className={'chip' + (['high', 'main'].includes(project.priority) ? ' flame' : '')}>{priorityLabel(project.priority)}</span>}
                {project.deadline && <span className="meta">due {shortDate(project.deadline)}</span>}
              </span>
            </button>)}</div>
            : <Empty title="No active projects">Talk to Eleanor to scope one, or start one from Work.</Empty>}
        </Card>

        {decisions.length > 0 && <Card kicker="Finish lines" title="Decisions to make">
          <div className="list">{decisions.map(item => <button key={item.project_id} className="list-row" onClick={() => nav.openProject(item.project_id)}>
            <span className="grow"><b>{item.title}</b><span className="sub">{item.missing[0]}</span></span><ArrowUpRight size={14} /></button>)}</div>
        </Card>}
      </div>

      <div className="stack">
        <Card kicker="Accountability" title="Today's commitments">
          {todays.length || carried.length ? <div>
            {[...carried, ...todays].map(item => <div key={item.id} className={'commit-row ' + item.status}>
              <button className="icon-button" aria-label={item.status === 'done' ? 'Mark not done' : 'Mark done'} onClick={() => setStatus(item, item.status === 'done' ? 'open' : 'done')}>
                {item.status === 'done' ? <Check size={16} color="var(--teal-text)" /> : <span style={{ width: 15, height: 15, border: '1.5px solid var(--muted)', borderRadius: 3 }} />}
              </button>
              <span className="grow" style={{ flex: 1 }}>{item.title}{item.for_date !== data.date && <span className="meta"> · from {dayLabel(item.for_date).toLowerCase()}</span>}</span>
              {item.status === 'open' && item.for_date !== data.date && <button className="btn btn-quiet btn-sm" onClick={() => setStatus(item, 'missed')}>Let go</button>}
              {item.status === 'missed' && <span className="chip ember">missed</span>}
            </div>)}
          </div> : <Empty title="No commitments yet">Choose one or two things you'll finish today. Your crew will check in on them tonight.</Empty>}
          {!todays.length && <form className="plan-compose" onSubmit={sharePlan}>
            <textarea rows={3} value={plan} onChange={event => setPlan(event.target.value)} placeholder="Tell the crew your day: what you're working on, what's booked, what's on your mind." aria-label="Tell the crew your day" />
            <button className="btn btn-primary btn-sm" disabled={planning || !plan.trim()}>{planning ? 'The crew is reading…' : 'Turn this into a plan'}</button>
          </form>}
          <form className="commit-add" onSubmit={event => { event.preventDefault(); void commit(draft); }}>
            <input value={draft} onChange={event => setDraft(event.target.value)} placeholder="I will…" aria-label="New commitment" />
            <button className="btn" disabled={busy || !draft.trim()} aria-label="Add commitment"><Plus size={16} /></button>
          </form>
        </Card>

        <Card kicker="Your crew" title="From the crew" action={<button className="btn btn-quiet btn-sm" onClick={() => nav.openChat(null)}>Open chat</button>}>
          {notes.map((note, index) => <div className="crew-note" key={`note-${index}`}>
            <Avatar name={note.speaker} crew={crew} small />
            <div><b>{note.speaker}</b> <span className="meta">briefing</span><p>{note.message}</p></div>
          </div>)}
          {data.briefing.notes_pending && !notes.length && <div className="crew-note"><span className="meta">The crew is writing today's notes…</span></div>}
          {data.crew_activity.slice(0, Math.max(1, 4 - notes.length)).map(item => <div className="crew-note" key={item.id}>
            <Avatar name={item.member || 'Crew'} crew={crew} small />
            <div style={{ flex: 1 }}><b>{item.member || 'Crew'}</b> <span className="meta">{item.kind === 'follow_up' ? 'follow-up' : item.kind === 'meeting' ? 'meeting' : 'check-in'} · {timeAgo(item.created_at)}</span>
              <p>{item.message}</p>
              {item.member_id && <button className="btn btn-quiet btn-sm" style={{ marginTop: 6, paddingLeft: 0 }} onClick={() => nav.openChat(item.member_id)}>Reply to {item.member}</button>}</div>
          </div>)}
          {!notes.length && !data.crew_activity.length && !data.briefing.notes_pending && <Empty title="Quiet so far">Check-ins arrive in the morning and evening.</Empty>}
        </Card>

        <Card kicker="Direction" title="Goals" action={<button className="btn btn-quiet btn-sm" onClick={() => nav.go('Work', 'goals')}>{data.goals.length ? 'All goals' : 'Add a goal'}</button>}>
          {data.goals.length ? data.goals.slice(0, 4).map(goal => <div className="goal-mini" key={goal.id}>
            <div className="row"><b><Target size={13} style={{ verticalAlign: -1, marginRight: 6, color: 'var(--gold)' }} />{goal.title}</b>
              <span className="meta">{goal.progress_percent === null ? goal.area : `${goal.progress_percent}%`}</span></div>
            {goal.progress_percent !== null && <Progress value={goal.progress_percent} tone="gold" />}
          </div>) : <Empty title="Name what you're working toward">Goals let the crew connect projects and income to the life you want.</Empty>}
        </Card>

        <Card kicker="Money" title="Creative income" action={<button className="btn btn-quiet btn-sm" onClick={() => nav.go('Work', 'money')}>Details</button>}>
          <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-end' }}>
            <div><span className="kicker">This month</span><div className="money-figure">{money(data.money.this_month_cents)}</div></div>
            <div style={{ textAlign: 'right' }}><span className="kicker">3-month avg</span><div style={{ fontWeight: 600 }}>{money(data.money.three_month_average_cents)}</div>
              {data.money.target_cents && <span className="meta">of {money(data.money.target_cents)} target</span>}</div>
          </div>
          {data.money.target_progress_percent !== null && <div style={{ marginTop: 10 }}><Progress value={data.money.target_progress_percent} tone="flame" /></div>}
          <div className="bars" aria-label="Income over the last six months">{months.map((month, index) =>
            <i key={month.month} className={index === months.length - 1 ? 'current' : ''} title={`${month.month}: ${money(month.received_cents)}`}
              style={{ height: `${Math.max(3, (month.received_cents / maxMonth) * 100)}%` }} />)}</div>
          <div className="bars-labels meta">{months.map(month => <span key={month.month}>{new Date(`${month.month}-01T12:00:00`).toLocaleDateString(undefined, { month: 'narrow' })}</span>)}</div>
          {data.money.outstanding_count > 0 && <p className="meta" style={{ marginTop: 10 }}>
            {money(data.money.outstanding_cents)} owed across {data.money.outstanding_count} invoice{data.money.outstanding_count === 1 ? '' : 's'}
            {data.money.overdue_cents > 0 && <span style={{ color: 'var(--ember-text)' }}> · {money(data.money.overdue_cents)} overdue</span>}</p>}
          <div className="list" style={{ marginTop: 10 }}><PathLine onOpen={() => nav.go('Work', 'path')} /></div>
        </Card>
      </div>
    </div>
  </>;
}

