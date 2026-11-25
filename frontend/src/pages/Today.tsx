import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Briefcase, CalendarClock, CalendarDays, Check, ChevronRight, CircleAlert, Crosshair, Lightbulb, ListChecks, MessagesSquare, Moon, ScrollText, Sparkles, Timer, Wand2 } from 'lucide-react';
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

type NowItem = { kind: string; label: string; title: string; quest: string; quest_id: number | null; mission_id: number | null; detail: string; next_step?: string; ongoing?: boolean };
type NowData = { mode: 'work' | 'event' | 'soon' | 'free' | 'rest'; headline: string; primary: NowItem | null; secondary: NowItem | null; day_job_quest_id: number | null };
type Suggestion = { key: string; kind: 'activate' | 'warning' | 'tidy'; title: string; body: string; quest_id?: number;
  actions: { label: string; do: 'activate' | 'finish' | 'open' | 'plan'; quest_id?: number }[] };
const MODE_ICON = { work: Briefcase, event: CalendarClock, soon: CalendarClock, free: Crosshair, rest: Moon };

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
  const live = useLoad(() => api<NowData>('/now'));
  const ideas = useLoad(() => api<Suggestion[]>('/suggestions'));
  // What's right for "now" changes as the day moves, so check again every minute.
  useEffect(() => { const timer = window.setInterval(() => { if (document.visibilityState === 'visible') void live.reload(); }, 60000); return () => window.clearInterval(timer); }, []);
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
      await Promise.all([board.reload(), today.reload(), live.reload(), ideas.reload()]);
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

    {(() => {
      const ctx = live.data;
      const item = ctx?.primary || (hero ? { kind: 'mission', label: 'Now', title: hero.title, quest: hero.quest_title, quest_id: hero.quest_id, mission_id: hero.mission_id, detail: hero.detail, next_step: hero.next_step || '', ongoing: hero.kind === 'ongoing' } : null);
      const aside = ctx?.secondary;
      const Icon = MODE_ICON[ctx?.mode || 'free'];
      const isMission = item && item.mission_id && item.kind === 'mission';
      return <section className={'objective-hero mode-' + (ctx?.mode || 'free') + (landing ? ' is-landing' : '')} aria-live="polite">
        <span className="kicker"><Icon size={13} /> {ctx?.headline || 'Current objective'}</span>
        {item ? <>
          {item.quest && <span className="objective-quest">{item.quest}</span>}
          <h1 className="objective-title">{item.title}</h1>
          {(item.next_step || item.detail) && <p className="objective-detail">{[item.next_step && item.kind === 'mission' && `Next step: ${item.next_step}`, item.detail].filter(Boolean).join(' · ')}</p>}
          <div className="objective-actions">
            {isMission && (item.ongoing
              ? <button className="btn btn-primary btn-lg" disabled={busy} onClick={() => act(() => post(`/project-tasks/${item.mission_id}/session`, { minutes: 60 }))}><Timer size={17} /> Log an hour</button>
              : <button className="btn btn-primary btn-lg" disabled={busy} onClick={() => act(() => patch(`/project-tasks/${item.mission_id}`, { status: 'done' }))}><Check size={17} /> Mission complete</button>)}
            {item.quest_id && <button className="btn btn-lg" onClick={() => nav.openProject(item.quest_id!)}>Open quest <ArrowUpRight size={15} /></button>}
            {item.kind === 'day_job' && ctx?.day_job_quest_id && <button className="btn btn-lg" onClick={() => nav.openProject(ctx.day_job_quest_id!)}>Add work tasks <ArrowUpRight size={15} /></button>}
          </div>
          {aside && <button className="objective-aside" onClick={() => aside.quest_id ? nav.openProject(aside.quest_id) : undefined}>
            <span className="kicker">{aside.label}</span>
            <b>{aside.title}</b>
            {aside.quest && aside.kind !== 'note' && <span className="meta">{aside.quest}{aside.detail && aside.kind === 'step' ? ` · ${aside.detail}` : ''}</span>}
          </button>}
        </> : <h1 className="objective-title is-empty">No missions waiting. Open the quest log and pick what to move forward.</h1>}
        {!board.data.has_active && <p className="meta objective-hint">No quests are active, so this is picked from everything in progress. Mark the ones you're focused on as active in the quest log.</p>}
        <button className="objective-log" onClick={() => nav.go('Work', 'projects')}><ScrollText size={15} /> Quest log <ChevronRight size={15} /></button>
      </section>;
    })()}

    {(ideas.data || []).length > 0 && <section className="today-section suggestions">
      <span className="kicker"><Lightbulb size={13} /> Suggestions</span>
      <div className="suggestion-list">{(ideas.data || []).slice(0, 3).map(item => <article key={item.key} className={'suggestion-card is-' + item.kind}>
        <b>{item.title}</b><p>{item.body}</p>
        <div className="row">
          {item.actions.map((action, index) => <button key={action.label} className={'btn btn-sm' + (index === 0 ? ' btn-primary' : '')} disabled={busy}
            onClick={() => action.do === 'open' ? nav.openProject(action.quest_id!) : action.do === 'plan' ? nav.go('Work', 'plan')
              : act(() => action.do === 'activate' ? post(`/quests/${action.quest_id}/active`, { active: true }) : patch(`/projects/${action.quest_id}`, { status: 'done', quest_active: false }))}>
            {action.label}</button>)}
          <button className="btn btn-sm btn-quiet" disabled={busy} onClick={() => act(() => post(`/suggestions/${item.key}/later`, {}))}>Not now</button>
        </div>
      </article>)}</div>
    </section>}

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
