import React, { useMemo, useState } from 'react';
import { CalendarClock, Check, Clock3, Play, Plus, X } from 'lucide-react';
import { api, asDate, Crew, del, Nudge, patch, post, Project, timeAgo } from '../lib/api';
import { Avatar, Card, Empty, Notice, PageHead, Skeleton, Tabs, useLoad } from '../components/ui';
import DailyBriefings from '../DailyBriefings';
import WeeklyReview from '../WeeklyReview';

export type InboxTab = 'all' | 'crew' | 'deadlines' | 'opportunities' | 'week' | 'meetings' | 'briefings';
type Pending = { id: number; conversation: string; speaker: string; summary: string; created_at: string };
type Meeting = { id: number; title: string; scheduled_at: string; recurrence: string; attendee_ids: string; status: string; transcript: string; summary: string; action_items: string; last_run_at: string | null };
type Turn = { speaker: string; content: string };

const GROUPS: Record<string, InboxTab> = {
  crew_review: 'crew', follow_up: 'crew', crew_chat: 'crew', meeting: 'crew',
  deadline: 'deadlines', task_deadline: 'deadlines', stale: 'deadlines', calendar_event: 'deadlines',
  opportunity: 'opportunities', opportunity_urgent: 'opportunities',
};
const KIND_LABEL: Record<string, string> = {
  crew_review: 'check-in', follow_up: 'follow-up', crew_chat: 'reply', meeting: 'meeting', deadline: 'deadline', task_deadline: 'task due',
  stale: 'gone quiet', calendar_event: 'calendar', opportunity: 'opportunity', opportunity_urgent: 'high fit', daily_briefing: 'briefing', weekly_review: 'your week', test: 'test',
};
const parse = <T,>(value: string, fallback: T): T => { try { return JSON.parse(value) as T; } catch { return fallback; } };
const toLocalInput = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

export type InboxNav = { openProject: (id: number) => void; openChat: (memberId?: number | null, key?: string) => void; go: (section: 'Opportunities' | 'Work' | 'Today' | 'Inbox', tab?: string) => void; quick: (id: number) => void };

function destination(item: Nudge, nav: InboxNav): (() => void) | null {
  const project = item.source_key?.match(/^(?:deadline|task-deadline)-(\d+)-/);
  if (project) return () => nav.openProject(Number(project[1]));
  if (['crew_review', 'follow_up', 'crew_chat'].includes(item.kind)) return () => nav.openChat(item.crew_member_id, item.crew_member_id ? undefined : 'main');
  if (item.kind.startsWith('opportunity')) return () => nav.go('Opportunities');
  if (item.kind === 'calendar_event') return () => nav.go('Work', 'calendar');
  if (item.kind === 'daily_briefing') return () => nav.go('Today');
  if (item.kind === 'weekly_review') return () => nav.go('Inbox', 'week');
  return null;
}

function MeetingsPanel({ crew, projects, onChanged }: { crew: Crew[]; projects: Project[]; onChanged: () => void }) {
  const { data, reload, error } = useLoad(() => api<Meeting[]>('/meetings'));
  const [title, setTitle] = useState('Weekly planning');
  const [when, setWhen] = useState(() => toLocalInput(new Date(Date.now() + 3600000)));
  const [recurrence, setRecurrence] = useState('weekly');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [taskTargets, setTaskTargets] = useState<Record<string, string>>({});
  const meetings = data || [];
  const scheduled = meetings.filter(item => item.status === 'scheduled').sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at));
  const recent = meetings.filter(item => item.last_run_at).sort((a, b) => asDate(b.last_run_at!).getTime() - asDate(a.last_run_at!).getTime()).slice(0, 5);

  async function create(event: React.FormEvent) {
    event.preventDefault(); setBusy(true);
    try { await post('/meetings', { title, scheduled_at: new Date(when).toISOString(), recurrence, attendee_ids: [] }); setNotice('Meeting scheduled.'); await reload(); }
    catch (e) { setNotice((e as Error).message); } finally { setBusy(false); }
  }
  async function run(id: number) {
    setBusy(true); setNotice('The crew is meeting now. This can take a minute.');
    try { await post(`/meetings/${id}/run`); setNotice('Meeting complete.'); await reload(); onChanged(); }
    catch (e) { setNotice((e as Error).message); } finally { setBusy(false); }
  }
  async function addTask(meeting: Meeting, index: number) {
    const projectId = taskTargets[`${meeting.id}-${index}`];
    if (!projectId) { setNotice('Choose a project for that action first.'); return; }
    try { await post(`/meetings/${meeting.id}/action-items/${index}/task`, { project_id: Number(projectId) }); setNotice('Added as a task.'); onChanged(); }
    catch (e) { setNotice((e as Error).message); }
  }
  return <div className="stack">
    {(notice || error) && <Notice error={!!error}>{error || notice}</Notice>}
    <div className="grid-2" style={{ alignItems: 'start' }}>
      <Card kicker="Bring everyone together" title="Schedule a crew meeting">
        <form onSubmit={create} className="stack" style={{ gap: 12 }}>
          <label>Meeting<input required value={title} onChange={e => setTitle(e.target.value)} /></label>
          <div className="form-grid"><label>When<input type="datetime-local" required value={when} onChange={e => setWhen(e.target.value)} /></label>
            <label>Repeat<select value={recurrence} onChange={e => setRecurrence(e.target.value)}><option value="none">Just once</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label></div>
          <p className="meta">The whole active crew ({crew.filter(member => member.active).map(member => member.name).join(', ') || 'none yet'}) attends.</p>
          <button className="btn btn-primary" disabled={busy}><Plus size={15} /> Schedule</button>
        </form>
      </Card>
      <Card kicker="Up next" title="Scheduled">
        {scheduled.length ? <div className="list">{scheduled.map(meeting => <div className="list-row" key={meeting.id}>
          <CalendarClock size={16} className="muted" />
          <span className="grow"><b>{meeting.title}</b><span className="sub">{asDate(meeting.scheduled_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}{meeting.recurrence !== 'none' ? ` · ${meeting.recurrence}` : ''}</span></span>
          <button className="btn btn-sm" disabled={busy} onClick={() => run(meeting.id)}><Play size={13} /> Meet now</button>
          <button className="icon-button" aria-label="Cancel meeting" onClick={async () => { await del(`/meetings/${meeting.id}`); await reload(); }}><X size={15} /></button>
        </div>)}</div> : <Empty title="No meetings scheduled" />}
      </Card>
    </div>
    {recent.map(meeting => {
      const actions = parse<string[]>(meeting.action_items, []);
      return <Card key={meeting.id} kicker={`Met ${asDate(meeting.last_run_at!).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}`} title={meeting.title}>
        <p style={{ whiteSpace: 'pre-line' }}>{meeting.summary}</p>
        {actions.length > 0 && <div className="list" style={{ marginTop: 12 }}>{actions.map((item, index) => <div className="list-row" key={index}>
          <span className="grow">{item}</span>
          <select style={{ width: 180, minHeight: 32 }} value={taskTargets[`${meeting.id}-${index}`] || ''} onChange={e => setTaskTargets({ ...taskTargets, [`${meeting.id}-${index}`]: e.target.value })} aria-label="Project for this action">
            <option value="">Project…</option>{projects.filter(p => p.status !== 'done').map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select>
          <button className="btn btn-sm" onClick={() => addTask(meeting, index)}>Add task</button>
        </div>)}</div>}
        <details style={{ marginTop: 12 }}><summary className="meta">Transcript</summary>
          {parse<Turn[]>(meeting.transcript, []).map((turn, index) => <p key={index} style={{ marginTop: 8 }}><b>{turn.speaker}</b> — {turn.content}</p>)}</details>
      </Card>;
    })}
  </div>;
}

export default function Inbox({ tab, setTab, crew, projects, nav, onChanged }: { tab: InboxTab; setTab: (tab: InboxTab) => void; crew: Crew[]; projects: Project[]; nav: InboxNav; onChanged: () => void }) {
  const nudges = useLoad(() => api<Nudge[]>('/nudges?limit=300'));
  const pending = useLoad(() => api<Pending[]>('/approvals/pending'));
  const [error, setError] = useState('');
  const members = useMemo(() => Object.fromEntries(crew.map(member => [member.id, member.name])), [crew]);
  const list = (nudges.data || []).filter(item => item.status !== 'dismissed' && (tab === 'all' || GROUPS[item.kind] === tab));
  const unread = (nudges.data || []).filter(item => item.status === 'unread').length;

  async function update(item: Nudge, status: string) {
    nudges.setData((nudges.data || []).map(row => row.id === item.id ? { ...row, status } : row));
    try { await patch(`/nudges/${item.id}`, { status, snooze_until: status === 'snoozed' ? new Date(Date.now() + 3 * 3600000).toISOString() : null }); onChanged(); }
    catch (e) { setError((e as Error).message); void nudges.reload(); }
  }
  async function readAll() { try { await post('/nudges/read-all'); await nudges.reload(); onChanged(); } catch (e) { setError((e as Error).message); } }

  return <>
    <PageHead kicker="Inbox" title="Inbox" intro="Check-ins, follow-ups, deadlines and discoveries in one place.">
      {unread > 0 && !['meetings', 'briefings', 'week'].includes(tab) && <button className="btn" onClick={readAll}><Check size={15} /> Mark all read</button>}
    </PageHead>
    <Tabs value={tab} onChange={setTab} options={[
      { value: 'all', label: <>All {unread > 0 && <span className="badge">{unread}</span>}</> }, { value: 'crew', label: 'Crew' }, { value: 'deadlines', label: 'Deadlines' },
      { value: 'opportunities', label: 'Opportunities' }, { value: 'week', label: 'Your week' }, { value: 'meetings', label: 'Meetings' }, { value: 'briefings', label: 'Briefings' }]} />
    {error && <Notice error>{error}</Notice>}
    {tab === 'week' ? <WeeklyReview crew={crew} onOpenChat={name => nav.openChat(crew.find(member => member.name === name)?.id ?? null)} />
      : tab === 'meetings' ? <MeetingsPanel crew={crew} projects={projects} onChanged={onChanged} />
      : tab === 'briefings' ? <DailyBriefings mode="archive" request={api} onProject={nav.openProject} onCalendar={() => nav.go('Work', 'calendar')} onOpportunities={() => nav.go('Opportunities')} />
      : <div className="stack">
        {tab === 'all' && (pending.data || []).length > 0 && <Card kicker="Waiting for you" title={`${pending.data!.length} proposal${pending.data!.length === 1 ? '' : 's'} to approve`}>
          <div className="list">{pending.data!.map(item => <button key={`${item.conversation}-${item.id}`} className="list-row" onClick={() => nav.openChat(null, item.conversation)}>
            <span className="grow"><b>{item.summary}</b><span className="sub">{item.speaker} · {timeAgo(item.created_at)}</span></span><span className="btn btn-sm">Review</span>
          </button>)}</div>
        </Card>}
        <Card>
          {nudges.loading && !nudges.data ? <Skeleton lines={5} /> : list.length ? <div>{list.map(item => {
            const open = destination(item, nav);
            return <article key={item.id} className={'inbox-row' + (item.status === 'unread' ? ' is-unread' : '')}>
              <span className="unread-dot" />
              <div style={{ minWidth: 0 }}>
                <div className="row" style={{ gap: 8 }}><span className="chip">{KIND_LABEL[item.kind] || item.kind.replaceAll('_', ' ')}</span>
                  {item.crew_member_id && members[item.crew_member_id] && <span className="row" style={{ gap: 6 }}><Avatar name={members[item.crew_member_id]} crew={crew} small /><span className="meta">{members[item.crew_member_id]}</span></span>}
                  <span className="meta">{timeAgo(item.created_at)}</span>
                  {item.status === 'snoozed' && item.snoozed_until && <span className="meta"><Clock3 size={11} /> until {asDate(item.snoozed_until).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span>}</div>
                <b style={{ display: 'block', marginTop: 6 }}>{item.title}</b>
                <p>{item.message.length > 600 ? `${item.message.slice(0, 600)}…` : item.message}</p>
                {open && <button className="btn btn-quiet btn-sm" style={{ paddingLeft: 0, marginTop: 4 }} onClick={() => { if (item.status === 'unread') void update(item, 'read'); open(); }}>
                  {['crew_review', 'follow_up', 'crew_chat'].includes(item.kind) ? 'Reply in chat' : 'Open'} →</button>}
              </div>
              <div className="actions">
                <button className="btn btn-sm" onClick={() => nav.quick(item.id)}>Respond</button>
                {item.status === 'unread' && <button className="btn btn-quiet btn-sm" onClick={() => update(item, 'read')}>Read</button>}
                {item.status !== 'snoozed' && <button className="btn btn-quiet btn-sm" onClick={() => update(item, 'snoozed')}>Snooze</button>}
                <button className="btn btn-quiet btn-sm" onClick={() => update(item, 'dismissed')}>Dismiss</button>
              </div>
            </article>;
          })}</div> : <Empty title="All clear">Nothing here needs your attention.</Empty>}
        </Card>
      </div>}
  </>;
}
