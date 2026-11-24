import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, CalendarDays, Check, ChevronRight, CircleAlert, Crosshair, ListChecks, MessagesSquare, ScrollText, Sparkles, Timer, Wand2 } from 'lucide-react';
import { api, Board, Crew, dayLabel, money, patch, post, TodayData, timeAgo } from '../lib/api';
import { Avatar, Notice, PageHead, Skeleton, useLoad } from '../components/ui';
import Checklist from '../Checklist';

type Nav = {
  openProject: (id: number) => void;
  openChat: (memberId?: number | null) => void;
  go: (section: 'Work' | 'Opportunities' | 'Inbox' | 'Settings', tab?: string) => void;
};

const KIND_ICON: Record<string, React.ReactNode> = {
  calendar: <CalendarDays size={15} />, booked: <CalendarDays size={15} />, opportunity: <Sparkles size={15} />,
  deadline: <CircleAlert size={15} />, opportunity_deadline: <Sparkles size={15} />,
};

function greeting(date = new Date()) {
  const hour = date.getHours();
  return hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
}

/** Counts up to a figure, so a number lands rather than just appearing. */
export function CountUp({ cents }: { cents: number }) {
  const [shown, setShown] = useState(0);
  const from = useRef(0);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { setShown(cents); return; }
    const start = performance.now(); const origin = from.current; let frame = 0;
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / 700);
      setShown(Math.round(origin + (cents - origin) * (1 - Math.pow(1 - progress, 3))));
      if (progress < 1) frame = requestAnimationFrame(tick); else from.current = cents;
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [cents]);
  return <>{money(shown)}</>;
}

export default function Today({ crew, nav, onChanged }: { crew: Crew[]; nav: Nav; onChanged: () => void }) {
  const today = useLoad(() => api<TodayData>('/today'));
  const board = useLoad(() => api<Board>('/quests/board'));
  const [busy, setBusy] = useState(false);
  const [landing, setLanding] = useState(false);
  const [error, setError] = useState('');

  const now = new Date();
  const kicker = now.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
  if ((today.loading && !today.data) || (board.loading && !board.data)) return <><PageHead kicker={kicker} title={`${greeting(now)}, Marcus`} /><div className="objective-hero"><Skeleton lines={3} /></div></>;
  if (!today.data || !board.data) return <><PageHead kicker={kicker} title={`${greeting(now)}, Marcus`} /><Notice error>{today.error || board.error || 'Today could not load.'}</Notice></>;

  const data = today.data;
  const hero = board.data.hero;
  const others = board.data.quests.filter(row => !hero || (row.quest_id !== hero.quest_id && row.objective?.mission_id !== hero.mission_id));
  const comingUp = data.steps.items.filter(item => item.kind !== 'task').slice(0, 4);
  const note = data.briefing.crew_notes?.[0];
  const activity = data.crew_activity[0];
  const months = data.money.months.slice(-12);
  const yearCents = months.reduce((sum, month) => sum + month.received_cents, 0);
  const biggestMonth = Math.max(1, ...months.map(month => month.received_cents));
  const freeTime = data.steps.available_work_minutes_today;

  async function act(action: () => Promise<unknown>) {
    setBusy(true); setError('');
    try {
      await action();
      // Let the finished objective drop away before the next one lands.
      setLanding(true);
      await Promise.all([board.reload(), today.reload()]);
      onChanged();
      window.setTimeout(() => setLanding(false), 450);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  return <>
    <PageHead kicker={kicker} title={`${greeting(now)}, Marcus`}>
      <button className="btn" onClick={() => nav.openChat(null)}><MessagesSquare size={15} /> Talk to the crew</button>
      <button className="btn" onClick={() => nav.go('Work', 'plan')}><Wand2 size={15} /> Plan my week</button>
    </PageHead>
    {error && <Notice error>{error}</Notice>}

    <section className={'objective-hero' + (landing ? ' is-landing' : '')} aria-live="polite">
      <span className="kicker"><Crosshair size={13} /> {hero ? `Current objective · ${hero.quest_title}` : 'Current objective'}</span>
      {hero ? <>
        <h1 className="objective-title">{hero.title}</h1>
        {(hero.next_step || hero.detail) && <p className="objective-detail">{[hero.next_step && `Next step: ${hero.next_step}`, hero.detail].filter(Boolean).join(' · ')}</p>}
        <div className="objective-actions">
          {hero.kind === 'ongoing'
            ? <button className="btn btn-primary btn-lg" disabled={busy} onClick={() => act(() => post(`/project-tasks/${hero.mission_id}/session`, { minutes: 60 }))}><Timer size={17} /> Log an hour</button>
            : <button className="btn btn-primary btn-lg" disabled={busy} onClick={() => act(() => patch(`/project-tasks/${hero.mission_id}`, { status: 'done' }))}><Check size={17} /> Mission complete</button>}
          <button className="btn btn-lg" onClick={() => nav.openProject(hero.quest_id)}>Open quest <ArrowUpRight size={15} /></button>
        </div>
      </> : <h1 className="objective-title is-empty">No missions waiting. Open the quest log and pick what to move forward.</h1>}
      {!board.data.has_active && <p className="meta objective-hint">No quests are active, so this is picked from everything in progress. Mark the ones you're focused on as active in the quest log.</p>}
      <button className="objective-log" onClick={() => nav.go('Work', 'projects')}><ScrollText size={15} /> Quest log <ChevronRight size={15} /></button>
    </section>

    <div className="today-grid">
      <div className="stack">
        {others.length > 0 && <section className="today-section">
          <span className="kicker">Active quests</span>
          <div className="quest-active-grid">{others.map(row => <button key={row.quest_id} className="quest-active-card" onClick={() => nav.openProject(row.quest_id)}>
            <span className="meta">{row.quest_type === 'main' ? 'Main quest' : 'Side quest'}</span><b>{row.title}</b>
            <span className="quest-active-objective">{row.objective ? row.objective.title : 'Add a mission to get going'}</span></button>)}</div>
        </section>}

        {comingUp.length > 0 && <section className="today-section">
          <span className="kicker">Coming up</span>
          <div className="list tile-list">{comingUp.map((item, index) => <button key={`${item.kind}-${item.title}-${index}`} className="list-row"
            onClick={() => item.project_id ? nav.openProject(item.project_id) : item.kind.startsWith('opportunity') ? nav.go('Opportunities') : nav.go('Work', 'calendar')}>
            <span className="kind-icon">{KIND_ICON[item.kind] || <ListChecks size={15} />}</span>
            <span className="grow"><b>{item.title}</b><span className="sub">{item.detail}</span></span>
            {item.date && <span className="meta">{dayLabel(item.date)}</span>}</button>)}</div>
        </section>}

        <Checklist nav={nav} collapsed />
      </div>

      <div className="stack">
        <button className="tally" onClick={() => nav.go('Work', 'money')}>
          <span className="kicker">Earned · last 12 months</span>
          <span className="tally-figure"><CountUp cents={yearCents} /></span>
          <span className="meta">{money(data.money.this_month_cents)} this month{data.money.target_cents ? ` · target ${money(data.money.target_cents)} a month` : ''}
            {data.money.outstanding_count > 0 ? ` · ${money(data.money.outstanding_cents)} owed` : ''}</span>
          <span className="tally-bars" aria-hidden>{months.map(month =>
            <i key={month.month} style={{ height: `${Math.max(4, (month.received_cents / biggestMonth) * 100)}%` }} />)}</span>
        </button>

        <div className="mini-stats">
          <div><span className="kicker">Free today</span><b>{freeTime === null ? '—' : `${Math.floor(freeTime / 60)}h ${freeTime % 60}m`}</b></div>
          {data.counts.approvals_pending > 0 && <button onClick={() => nav.go('Inbox')}><span className="kicker">Waiting on you</span><b>{data.counts.approvals_pending}</b></button>}
        </div>

        {(note || activity) && <section className="crew-line">
          <Avatar name={note ? note.speaker : activity?.member || 'Crew'} crew={crew} small />
          <div><b>{note ? note.speaker : activity?.member || 'Crew'}</b> <span className="meta">{note ? 'today' : activity ? timeAgo(activity.created_at) : ''}</span>
            <p>{note ? note.message : activity?.message}</p>
            <button className="btn btn-quiet btn-sm" onClick={() => nav.openChat(note ? null : activity?.member_id)}>Reply</button></div>
        </section>}
      </div>
    </div>
  </>;
}
