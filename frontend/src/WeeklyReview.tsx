import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { api, Crew, money, post } from './lib/api';
import { Avatar, Card, Empty, Notice, Skeleton, useLoad } from './components/ui';

type ProjectRow = { id: number; title: string; priority: string; hours: number };
type Content = {
  from: string; to: string; projects: ProjectRow[]; other_hours: number; goals: { title: string; hours: number; projects: string[] }[];
  commitments: { kept: number; let_go: number; open: number; let_go_titles: string[] }; repeated: string[]; tasks_done: number; neglected: string[];
  money: { received_cents: number; month_cents: number; target_cents: number | null; overdue_cents: number; overdue_count: number };
  closing: { title: string; deadline: string }[]; note: string; decision: string; author: string; model: string;
};
type Review = { id: number; week_key: string; created_at: string; content: Content };

const shortDay = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' });

function Hours({ title, hours, most, flagged }: { title: string; hours: number; most: number; flagged?: boolean }) {
  return <div className="week-bar" title={`${title}: ${hours} scheduled hours`}>
    <span className="week-bar-label">{title}{flagged && <em> · high priority</em>}</span>
    <span className="week-bar-track"><span className="week-bar-fill" style={{ width: `${most ? Math.max(hours ? 2 : 0, hours / most * 100) : 0}%` }} /></span>
    <span className="week-bar-value">{hours}h</span>
  </div>;
}

export default function WeeklyReview({ crew, onOpenChat }: { crew: Crew[]; onOpenChat: (memberName: string) => void }) {
  const reviews = useLoad(() => api<Review[]>('/weekly-reviews'));
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function generate() {
    setBusy(true); setError('');
    try { await post('/weekly-reviews/generate'); setIndex(0); await reviews.reload(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const refresh = <button className="btn btn-sm" disabled={busy} onClick={generate}><RefreshCw size={14} /> {busy ? 'Reading your week…' : 'Run it now'}</button>;
  if (reviews.loading && !reviews.data) return <Card><Skeleton lines={5} /></Card>;
  const review = reviews.data?.[index];
  if (!review) return <div className="stack">{error && <Notice error>{error}</Notice>}<Card>
    <Empty title="No weekly review yet">It arrives on Friday afternoon. Run one now to see how this week looks so far.</Empty>
    <div className="row" style={{ justifyContent: 'center', marginTop: 12 }}>{refresh}</div></Card></div>;
  const week = review.content;
  const most = Math.max(...week.projects.map(row => row.hours), week.other_hours, 0);
  const { kept, let_go: letGo, open } = week.commitments;
  return <div className="stack">
    {error && <Notice error>{error}</Notice>}
    <Card kicker={`${shortDay(week.from)} to ${shortDay(week.to)}`} title="Your week, honestly" action={index === 0 ? refresh : undefined}>
      {week.author && <div className="row" style={{ gap: 8, marginBottom: 10 }}><Avatar name={week.author} crew={crew} small /><span className="meta">{week.author}{week.model ? ` · ${week.model}` : ''}</span></div>}
      <p>{week.note}</p>
      <div className="week-decision"><span className="kicker">One decision for next week</span><b>{week.decision}</b>
        {week.author && <button className="btn btn-quiet btn-sm" style={{ paddingLeft: 0 }} onClick={() => onOpenChat(week.author)}>Talk it through with {week.author} →</button>}</div>
    </Card>
    <div className="grid-2" style={{ alignItems: 'start' }}>
      <Card kicker="Calendar, not a timesheet" title="Where the scheduled time went">
        {week.projects.length || week.other_hours ? <div className="week-bars">
          {week.projects.map(row => <Hours key={row.id} title={row.title} hours={row.hours} most={most} flagged={row.priority === 'high' && row.hours < 1} />)}
          {week.other_hours > 0 && <Hours title="Everything else" hours={week.other_hours} most={most} />}
        </div> : <p className="muted">No scheduled time this week.</p>}
        {week.goals.length > 0 && <div className="week-goals"><span className="kicker">Against your goals</span>{week.goals.map(goal => <div key={goal.title} className="row" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}>
          <span>{goal.title}{!goal.projects.length && <span className="meta"> · no project linked</span>}</span><b>{goal.hours}h</b></div>)}</div>}
      </Card>
      <div className="stack">
        <Card kicker="What you said you'd do" title="Commitments">
          <div className="week-stats"><div><b>{kept}</b><span>kept</span></div><div><b>{letGo}</b><span>let go</span></div><div><b>{open}</b><span>still open</span></div><div><b>{week.tasks_done}</b><span>tasks finished</span></div></div>
          {week.repeated.length > 0 && <p className="meta" style={{ marginTop: 10 }}>Slipped more than once: {week.repeated.join(', ')}</p>}
        </Card>
        <Card kicker="The money" title="Income">
          <div className="week-stats"><div><b>{money(week.money.received_cents)}</b><span>this week</span></div><div><b>{money(week.money.month_cents)}</b><span>this month{week.money.target_cents ? ` of ${money(week.money.target_cents)}` : ''}</span></div></div>
          {week.money.overdue_count > 0 && <p className="meta" style={{ marginTop: 10 }}>{week.money.overdue_count} overdue invoice{week.money.overdue_count === 1 ? '' : 's'}: {money(week.money.overdue_cents)}</p>}
        </Card>
        {week.closing.length > 0 && <Card kicker="Next two weeks" title="Closing soon">{week.closing.map(item => <div key={item.title} className="row" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}><span>{item.title}</span><span className="meta">{shortDay(item.deadline)}</span></div>)}</Card>}
      </div>
    </div>
    {(reviews.data?.length || 0) > 1 && <div className="row" style={{ justifyContent: 'space-between' }}>
      <button className="btn btn-quiet btn-sm" disabled={index >= reviews.data!.length - 1} onClick={() => setIndex(index + 1)}>← Earlier week</button>
      <button className="btn btn-quiet btn-sm" disabled={index === 0} onClick={() => setIndex(index - 1)}>Later week →</button></div>}
  </div>;
}
