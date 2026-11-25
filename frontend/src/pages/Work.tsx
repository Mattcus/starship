import React, { useMemo, useState } from 'react';
import { Check, Plus, Wand2 } from 'lucide-react';
import { api, asDate, Block, del, patch, post, Project, shortDate } from '../lib/api';
import { Card, Modal, Notice, PageHead, Tabs, useLoad } from '../components/ui';
import QuestLog from '../QuestLog';
import QuestPage from '../QuestPage';
import CalendarPage from '../Calendar';
import MoneyPage from './Money';

// 'projects' is the quest log; 'goals' stays only so old links still land there.
export type WorkTab = 'projects' | 'goals' | 'plan' | 'calendar' | 'money' | 'path';

const blankProject = (): Partial<Project> => ({
  title: '', description: '', type: 'finite', work_type: 'unspecified', category: 'General', status: 'idea', progress: 0,
  deadline: null, deadline_status: 'unknown', scope_status: 'unknown', cadence: '', priority: 'medium', tags: '', notes: '', goal_id: null, quest_type: 'side', parent_id: null,
});

export function ProjectEditor({ project, quests, parentId, onClose, onSaved }: { project: Project | null; quests: Project[]; parentId?: number | null; onClose: () => void; onSaved: (project?: Project) => void }) {
  const [form, setForm] = useState<Partial<Project>>(project ? { ...project } : { ...blankProject(), parent_id: parentId ?? null, status: parentId ? 'active' : 'idea' });
  // A quest can't sit inside itself or anything inside it.
  const inside = useMemo(() => { const found = new Set<number>(); if (!project) return found; const queue = [project.id];
    while (queue.length) { const id = queue.shift()!; if (found.has(id)) continue; found.add(id); quests.filter(row => row.parent_id === id).forEach(row => queue.push(row.id)); } return found; }, [project, quests]);
  const [error, setError] = useState('');
  const set = (changes: Partial<Project>) => setForm(current => ({ ...current, ...changes }));
  async function save(event: React.FormEvent) {
    event.preventDefault(); setError('');
    try {
      const saved = project ? await patch<Project>(`/projects/${project.id}`, form) : await post<Project>('/projects', form);
      onSaved(saved);
    } catch (e) { setError((e as Error).message); }
  }
  async function remove() {
    if (!project || !window.confirm(`Delete “${project.title}” and its missions? Its sub-quests move up a level. This can't be undone.`)) return;
    try { await del(`/projects/${project.id}`); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={project ? 'Edit quest' : parentId ? 'New sub-quest' : 'New quest'} kicker={project ? 'Quest details' : 'Start something'} onClose={onClose}>
    <form onSubmit={save}>
      <div className="form-grid">
        <label className="span-2">Title<input required autoFocus value={form.title || ''} onChange={e => set({ title: e.target.value })} placeholder="What are you working towards?" /></label>
        <label>Inside quest<select value={form.parent_id ?? ''} onChange={e => set({ parent_id: e.target.value ? Number(e.target.value) : null })}>
          <option value="">Nothing: a top-level quest</option>{quests.filter(row => !inside.has(row.id)).map(row => <option key={row.id} value={row.id}>{row.title}</option>)}</select></label>
        <label>Kind of quest<select value={form.quest_type || 'side'} onChange={e => set({ quest_type: e.target.value as 'main' | 'side' })}>
          <option value="main">Main quest: a big thing you're working towards</option><option value="side">Side quest</option></select></label>
        <label className="check-row span-2"><input type="checkbox" checked={!!form.is_day_job} onChange={e => set({ is_day_job: e.target.checked })} />
          <span>This is my day job<small className="meta"> Its missions come up while you're at work, and it never competes with your creative work.</small></span></label>
        <label className="span-2">Finish line<textarea rows={3} value={form.description || ''} onChange={e => set({ description: e.target.value })} placeholder="What does done look like?" /></label>
        <label>Status<select value={form.status} onChange={e => set({ status: e.target.value })}>{['idea', 'active', 'blocked', 'paused', 'done'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Priority<select value={form.priority} onChange={e => set({ priority: e.target.value })}>{['low', 'medium', 'high'].map(value => <option key={value}>{value}</option>)}<option value="main">Main focus (taking most of my time)</option></select></label>
        <label>Deadline<input type="date" value={form.deadline || ''} onChange={e => set({ deadline: e.target.value || null, deadline_status: e.target.value ? 'has_deadline' : form.deadline_status })} /></label>
        <label>No deadline?<select value={form.deadline_status} onChange={e => set({ deadline_status: e.target.value })}><option value="unknown">Not decided</option><option value="has_deadline">Has a deadline</option><option value="no_deadline">Confirmed: no deadline</option></select></label>
        <label>Scope<select value={form.scope_status} onChange={e => set({ scope_status: e.target.value })}><option value="unknown">Not decided</option><option value="defined">Defined finish line</option><option value="open_ended">Open-ended</option></select></label>
        <label>Kind of work<select value={form.work_type} onChange={e => set({ work_type: e.target.value })}><option value="unspecified">Not set</option><option value="commission">Paid commission</option><option value="personal">Personal project</option><option value="other">Other creative work</option></select></label>
        {form.priority === 'main' && <>
          <p className="muted span-2" style={{ fontSize: 14 }}>For a musical run, a shoot or a holiday. Other work drops to small pieces in your real gaps, then everything returns to normal on the end date.</p>
          <label>From<input type="date" value={form.focus_from || ''} onChange={e => set({ focus_from: e.target.value || null })} /></label>
          <label>Until<input type="date" value={form.focus_until || ''} onChange={e => set({ focus_until: e.target.value || null })} /></label>
          <label className="check-label span-2"><input type="checkbox" checked={!!form.focus_all_in} onChange={e => set({ focus_all_in: e.target.checked })} /> Suggest nothing else during this (a holiday, say)</label>
        </>}
        <label>Expected income (AUD)<input type="number" min="0" value={form.expected_income_cents != null ? form.expected_income_cents / 100 : ''} onChange={e => set({ expected_income_cents: e.target.value ? Math.round(Number(e.target.value) * 100) : null })} placeholder="Used in your forecast" /></label>
        <label>Expected around<input type="date" value={form.expected_income_on || ''} onChange={e => set({ expected_income_on: e.target.value || null })} /></label>
        <label className="check-label span-2"><input type="checkbox" checked={!!form.income_repeats_monthly} onChange={e => set({ income_repeats_monthly: e.target.checked })} /> That amount repeats every month from then</label>
        <label>Money target (AUD)<input type="number" min="0" value={form.target_cents != null ? form.target_cents / 100 : ''} onChange={e => set({ target_cents: e.target.value ? Math.round(Number(e.target.value) * 100) : null })} /></label>
        <label>Target is<select value={form.target_period || 'total'} onChange={e => set({ target_period: e.target.value as 'total' | 'monthly' })}><option value="total">A total</option><option value="monthly">Per month</option></select></label>
        <label className="span-2">Notes<textarea rows={2} value={form.notes || ''} onChange={e => set({ notes: e.target.value })} /></label>
      </div>
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions">
        {project && <button type="button" className="btn btn-danger" onClick={remove}>Delete</button>}
        <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary"><Check size={15} /> Save quest</button>
      </div>
    </form>
  </Modal>;
}

type Plan = { batch: string; blocks: Block[]; unplaced: { id: number; title: string; project: string }[]; daily_focus_minutes: number; calendar_fresh: boolean; calendar_last_sync: string | null;
  already_booked: { project_id: number; project: string; hours: number; sessions: number; next_at: string; covers: string[] }[]; held_back: number; free_hours: number; focus: { project: string; until: string | null; all_in: boolean }[] };

function PlanTab({ onOpenProject }: { onOpenProject: (id: number) => void }) {
  const pendingBlocks = useLoad(() => api<Block[]>('/calendar/blocks'));
  const [plan, setPlan] = useState<Plan | null>(null);
  const [states, setStates] = useState<Record<number, 'approved' | 'failed' | 'dismissed'>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const pending = (pendingBlocks.data || []).filter(block => block.status === 'proposed' && block.plan_batch && new Date(block.end_at) > new Date());
  const blocks = plan ? plan.blocks : pending;
  const batch = plan?.batch || pending[0]?.plan_batch;
  const byDay = useMemo(() => {
    const groups = new Map<string, Block[]>();
    for (const block of blocks) {
      const key = new Date(block.start_at.endsWith('Z') || block.start_at.includes('+') ? block.start_at : `${block.start_at}Z`).toDateString();
      groups.set(key, [...(groups.get(key) || []), block]);
    }
    return [...groups.entries()];
  }, [blocks]);
  const toDate = (value: string) => new Date(value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`);

  async function makePlan() {
    setBusy(true); setError(''); setNotice(''); setStates({});
    try { const result = await post<Plan>('/planning/week'); setPlan(result); if (!result.blocks.length) setNotice(result.already_booked.length ? 'Your calendar already has this week covered, so nothing new is needed.' : 'Nothing new to schedule this week.'); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function approve(ids?: number[]) {
    if (!batch) return;
    setBusy(true); setError('');
    try {
      const result = await post<{ approved: number[]; failed: { id: number; error: string }[] }>(`/planning/batches/${batch}/approve`, { block_ids: ids ?? null });
      setStates(current => ({ ...current, ...Object.fromEntries(result.approved.map(id => [id, 'approved'])), ...Object.fromEntries(result.failed.map(item => [item.id, 'failed'])) }));
      setNotice(`${result.approved.length} block${result.approved.length === 1 ? '' : 's'} added to your calendar.` + (result.failed.length ? ` ${result.failed.length} couldn't be added: ${result.failed[0].error}` : ''));
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function dismiss() {
    if (!batch) return;
    await post(`/planning/batches/${batch}/dismiss`);
    setPlan(null); setStates({}); setNotice('Plan cleared.'); void pendingBlocks.reload();
  }
  return <div className="stack">
    <Card kicker="Eleanor's planner" title="Plan the week" action={<button className="btn btn-primary" disabled={busy} onClick={makePlan}><Wand2 size={15} /> {blocks.length ? 'Re-plan' : 'Plan my week'}</button>}>
      <p className="muted">Starts from what's already on your calendar, then fits what's next on each project into the gaps over the next seven days, earliest due dates first. Shows and other fixed dates are planned around, not planned. Nothing goes on your calendar until you approve it.</p>
      {plan && <p className="meta" style={{ marginTop: 8 }}>About {plan.free_hours}h free this week, inside the hours set in Settings → System.</p>}
      {plan?.focus.map(item => <p key={item.project} className="meta" style={{ marginTop: 4 }}>{item.project} is your main focus{item.until ? ` until ${shortDate(item.until)}` : ''}, so {item.all_in ? "nothing else is being suggested" : 'other work is kept to small pieces in the gaps'}.</p>)}
      {plan && !plan.calendar_fresh && <div style={{ marginTop: 12 }}><Notice error>Your calendar hasn't synced in the last 24 hours, so some blocks could clash. Sync it from the Calendar tab first.</Notice></div>}
    </Card>
    {error && <Notice error>{error}</Notice>}{notice && <Notice>{notice}</Notice>}
    {plan && plan.already_booked.length > 0 && <Card kicker="Already on your calendar" title="Time you've already set aside">
      <div className="list">{plan.already_booked.map(row => <button className="list-row" key={row.project_id} onClick={() => onOpenProject(row.project_id)}>
        <span className="grow"><b>{row.project}</b><span className="sub">{row.covers.length ? `Covers ${row.covers.join(', ')}` : 'Meetings and other time on this project'} · next {asDate(row.next_at).toLocaleDateString(undefined, { weekday: 'short' })} {asDate(row.next_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span></span>
        <span className="mono">{row.hours}h</span></button>)}</div>
    </Card>}
    {blocks.length > 0 && <Card kicker={`${blocks.length} proposed block${blocks.length === 1 ? '' : 's'}`} title="Proposed schedule"
      action={<div className="row"><button className="btn btn-quiet btn-sm" disabled={busy} onClick={dismiss}>Discard</button>
        <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => approve()}><Check size={14} /> Approve all</button></div>}>
      {byDay.map(([day, rows]) => <div className="plan-day" key={day}>
        <span className="kicker">{new Date(day).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' })}</span>
        {rows.map(block => <div key={block.id} className={'plan-block ' + (states[block.id] || '')}>
          <span className="time">{toDate(block.start_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}–{toDate(block.end_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span>
          <button className="btn btn-quiet btn-sm" style={{ flex: 1, justifyContent: 'flex-start', whiteSpace: 'normal', textAlign: 'left' }} onClick={() => block.project_id && onOpenProject(block.project_id)}>{block.title}</button>
          {states[block.id] === 'approved' ? <span className="chip teal">added</span> : states[block.id] === 'failed' ? <span className="chip ember">failed</span>
            : <button className="btn btn-sm" disabled={busy} onClick={() => approve([block.id])}>Approve</button>}
        </div>)}
      </div>)}
    </Card>}
    {plan && plan.held_back > 0 && <p className="meta">{plan.held_back} later task{plan.held_back === 1 ? ' is' : 's are'} waiting for the ones ahead of {plan.held_back === 1 ? 'it' : 'them'} to finish.</p>}
    {plan && plan.unplaced.length > 0 && <Card kicker="Didn't fit" title="Not scheduled this week">
      <div className="list">{plan.unplaced.map(task => <div className="list-row" key={task.id}><span className="grow">{task.title}<span className="sub">{task.project}</span></span></div>)}</div>
      <p className="meta" style={{ marginTop: 8 }}>Maya would remind you: an over-full week isn't a plan. Consider dropping or deferring some of these.</p>
    </Card>}
  </div>;
}

export default function Work({ tab, setTab, projects, projectId, setProjectId, onChanged, onOpenOpportunities }: {
  tab: WorkTab; setTab: (tab: WorkTab) => void; projects: Project[]; projectId: number | null; setProjectId: (id: number | null) => void; onChanged: () => void; onOpenOpportunities: () => void;
}) {
  const [editing, setEditing] = useState<{ quest: Project | null; parentId?: number | null } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const shown = tab === 'goals' ? 'projects' : tab === 'path' ? 'money' : tab;
  const changed = () => { setRefreshKey(key => key + 1); onChanged(); };

  const editor = editing && <ProjectEditor project={editing.quest} quests={projects} parentId={editing.parentId} onClose={() => setEditing(null)}
    onSaved={saved => { const wasNew = !editing.quest; setEditing(null); changed(); if (!saved) setProjectId(null); else if (wasNew) setProjectId(saved.id); }} />;

  if (projectId) return <>
    <QuestPage key={`${projectId}-${refreshKey}`} questId={projectId} onBack={() => setProjectId(null)} onOpen={setProjectId}
      onEdit={quest => setEditing({ quest })} onNewSubQuest={parent => setEditing({ quest: null, parentId: parent.id })} onChanged={onChanged} />
    {editor}
  </>;

  return <>
    <PageHead kicker="Work" title={{ projects: 'Quest log', goals: 'Quest log', plan: 'Plan', calendar: 'Calendar', money: 'Money' }[shown]}
      intro={{ projects: 'Everything you are working towards, and the next mission on each.', goals: '', plan: 'Turn open missions into time on the calendar.',
        calendar: 'Your synced calendar and proposed work blocks.', money: 'What has come in, what is owed, and where you stand against your target.', path: 'How close you are to leaving the day job, and what would get you there fastest.' }[shown]} />
    <Tabs value={shown} onChange={setTab} options={[
      { value: 'projects', label: 'Quests' }, { value: 'plan', label: 'Plan week' },
      { value: 'calendar', label: 'Calendar' }, { value: 'money', label: 'Money' }]} />
    {shown === 'projects' && <QuestLog onOpen={setProjectId} onNew={() => setEditing({ quest: null })} refreshKey={refreshKey} />}
    {shown === 'plan' && <PlanTab onOpenProject={setProjectId} />}
    {shown === 'calendar' && <CalendarPage projects={projects} request={api} />}
    {shown === 'money' && <MoneyPage projects={projects} onOpenProject={setProjectId} onOpenOpportunities={onOpenOpportunities} />}
    {editor}
  </>;
}
