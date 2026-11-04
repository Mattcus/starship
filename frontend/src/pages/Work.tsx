import React, { useMemo, useState } from 'react';
import { Check, Plus, Target, Wand2 } from 'lucide-react';
import { api, asDate, Block, del, Goal, patch, post, priorityLabel, Project, shortDate } from '../lib/api';
import { Card, Empty, Modal, Notice, PageHead, Progress, Skeleton, Tabs, useLoad } from '../components/ui';
import ProjectDetail from '../ProjectDetail';
import CalendarPage from '../Calendar';
import MoneyPage from './Money';
import PathPage from '../PathPage';

export type WorkTab = 'projects' | 'goals' | 'plan' | 'calendar' | 'money' | 'path';

const blankProject = (): Partial<Project> => ({
  title: '', description: '', type: 'finite', work_type: 'unspecified', category: 'General', status: 'idea', progress: 0,
  deadline: null, deadline_status: 'unknown', scope_status: 'unknown', cadence: '', priority: 'medium', tags: '', notes: '', goal_id: null,
});

export function ProjectEditor({ project, goals, onClose, onSaved }: { project: Project | null; goals: Goal[]; onClose: () => void; onSaved: (project?: Project) => void }) {
  const [form, setForm] = useState<Partial<Project>>(project ? { ...project } : blankProject());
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
    if (!project || !window.confirm(`Delete “${project.title}” and its tasks? This can't be undone.`)) return;
    try { await del(`/projects/${project.id}`); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={project ? 'Edit project' : 'New project'} kicker={project ? 'Project details' : 'Start something'} onClose={onClose}>
    <form onSubmit={save}>
      <div className="form-grid">
        <label className="span-2">Title<input required autoFocus value={form.title || ''} onChange={e => set({ title: e.target.value })} placeholder="What are you making?" /></label>
        <label className="span-2">Finish line<textarea rows={3} value={form.description || ''} onChange={e => set({ description: e.target.value })} placeholder="What does done look like?" /></label>
        <label>Status<select value={form.status} onChange={e => set({ status: e.target.value })}>{['idea', 'active', 'blocked', 'paused', 'done'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Priority<select value={form.priority} onChange={e => set({ priority: e.target.value })}>{['low', 'medium', 'high'].map(value => <option key={value}>{value}</option>)}<option value="main">Main focus (taking most of my time)</option></select></label>
        <label>Deadline<input type="date" value={form.deadline || ''} onChange={e => set({ deadline: e.target.value || null, deadline_status: e.target.value ? 'has_deadline' : form.deadline_status })} /></label>
        <label>No deadline?<select value={form.deadline_status} onChange={e => set({ deadline_status: e.target.value })}><option value="unknown">Not decided</option><option value="has_deadline">Has a deadline</option><option value="no_deadline">Confirmed: no deadline</option></select></label>
        <label>Scope<select value={form.scope_status} onChange={e => set({ scope_status: e.target.value })}><option value="unknown">Not decided</option><option value="defined">Defined finish line</option><option value="open_ended">Open-ended</option></select></label>
        <label>Kind of work<select value={form.work_type} onChange={e => set({ work_type: e.target.value })}><option value="unspecified">Not set</option><option value="commission">Paid commission</option><option value="personal">Personal project</option><option value="other">Other creative work</option></select></label>
        <label className="span-2">Serves goal<select value={form.goal_id ?? ''} onChange={e => set({ goal_id: e.target.value ? Number(e.target.value) : null })}><option value="">No goal linked</option>{goals.map(goal => <option key={goal.id} value={goal.id}>{goal.title}</option>)}</select></label>
        {form.priority === 'main' && <>
          <p className="muted span-2" style={{ fontSize: 14 }}>For a musical run, a shoot or a holiday. Other work drops to small pieces in your real gaps, then everything returns to normal on the end date.</p>
          <label>From<input type="date" value={form.focus_from || ''} onChange={e => set({ focus_from: e.target.value || null })} /></label>
          <label>Until<input type="date" value={form.focus_until || ''} onChange={e => set({ focus_until: e.target.value || null })} /></label>
          <label className="check-label span-2"><input type="checkbox" checked={!!form.focus_all_in} onChange={e => set({ focus_all_in: e.target.checked })} /> Suggest nothing else during this (a holiday, say)</label>
        </>}
        <label>Expected income (AUD)<input type="number" min="0" value={form.expected_income_cents != null ? form.expected_income_cents / 100 : ''} onChange={e => set({ expected_income_cents: e.target.value ? Math.round(Number(e.target.value) * 100) : null })} placeholder="Used in your forecast" /></label>
        <label>Expected around<input type="date" value={form.expected_income_on || ''} onChange={e => set({ expected_income_on: e.target.value || null })} /></label>
        <label className="check-label span-2"><input type="checkbox" checked={!!form.income_repeats_monthly} onChange={e => set({ income_repeats_monthly: e.target.checked })} /> That amount repeats every month from then</label>
        <label className="span-2">Notes<textarea rows={2} value={form.notes || ''} onChange={e => set({ notes: e.target.value })} /></label>
      </div>
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions">
        {project && <button type="button" className="btn btn-danger" onClick={remove}>Delete</button>}
        <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary"><Check size={15} /> Save project</button>
      </div>
    </form>
  </Modal>;
}

function GoalEditor({ goal, onClose, onSaved }: { goal: Goal | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Partial<Goal>>(goal ? { ...goal } : { title: '', area: 'career', why: '', target_date: null, tracks: 'manual', metric_label: '', target_value: null, current_value: null, status: 'active' });
  const [error, setError] = useState('');
  const set = (changes: Partial<Goal>) => setForm(current => ({ ...current, ...changes }));
  const numberOrNull = (value: string) => value === '' ? null : Number(value);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    const body = { title: form.title, area: form.area, why: form.why, target_date: form.target_date || null, tracks: form.tracks,
      metric_label: form.metric_label, target_value: form.target_value, current_value: form.tracks === 'manual' ? form.current_value : undefined, status: form.status };
    try { if (goal) await patch(`/goals/${goal.id}`, body); else await post('/goals', body); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  async function remove() {
    if (!goal || !window.confirm(`Delete the goal “${goal.title}”? Linked projects stay.`)) return;
    try { await del(`/goals/${goal.id}`); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={goal ? 'Edit goal' : 'New goal'} kicker="Direction" onClose={onClose}>
    <form onSubmit={save}>
      <div className="form-grid">
        <label className="span-2">Goal<input required autoFocus value={form.title || ''} onChange={e => set({ title: e.target.value })} placeholder="e.g. Earn my living from creative work" /></label>
        <label>Area<select value={form.area} onChange={e => set({ area: e.target.value })}>{['career', 'creative', 'financial', 'wellbeing', 'life'].map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Target date<input type="date" value={form.target_date || ''} onChange={e => set({ target_date: e.target.value || null })} /></label>
        <label className="span-2">Why it matters<textarea rows={2} value={form.why || ''} onChange={e => set({ why: e.target.value })} placeholder="The crew uses this to keep advice grounded in what you care about." /></label>
        <label>Measure progress by<select value={form.tracks} onChange={e => set({ tracks: e.target.value })}>
          <option value="manual">A number I update</option><option value="monthly_income">Monthly creative income (3-month average)</option><option value="projects_shipped">Linked projects shipped</option></select></label>
        <label>Target{form.tracks === 'monthly_income' ? ' ($ per month)' : ''}<input type="number" min="0" step="any" value={form.target_value ?? ''} onChange={e => set({ target_value: numberOrNull(e.target.value) })} /></label>
        {form.tracks === 'manual' && <><label>What you're counting<input value={form.metric_label || ''} onChange={e => set({ metric_label: e.target.value })} placeholder="e.g. releases, clients" /></label>
          <label>Current value<input type="number" min="0" step="any" value={form.current_value ?? ''} onChange={e => set({ current_value: numberOrNull(e.target.value) })} /></label></>}
        {goal && <label>Status<select value={form.status} onChange={e => set({ status: e.target.value })}>{['active', 'achieved', 'paused', 'dropped'].map(value => <option key={value}>{value}</option>)}</select></label>}
      </div>
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions">
        {goal && <button type="button" className="btn btn-danger" onClick={remove}>Delete</button>}
        <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary"><Check size={15} /> Save goal</button>
      </div>
    </form>
  </Modal>;
}

function ProjectsTab({ projects, goals, onOpen, onNew }: { projects: Project[]; goals: Goal[]; onOpen: (id: number) => void; onNew: () => void }) {
  const [filter, setFilter] = useState<'active' | 'ideas' | 'done' | 'all'>('active');
  const [query, setQuery] = useState('');
  const goalTitle = (id: number | null) => goals.find(goal => goal.id === id)?.title;
  const shown = projects.filter(project => {
    const matches = !query || `${project.title} ${project.description} ${project.tags}`.toLowerCase().includes(query.toLowerCase());
    const status = filter === 'all' || (filter === 'active' && ['active', 'blocked', 'paused'].includes(project.status))
      || (filter === 'ideas' && project.status === 'idea') || (filter === 'done' && project.status === 'done');
    return matches && status;
  });
  const order = { blocked: 0, active: 1, paused: 2, idea: 3, done: 4 } as Record<string, number>;
  return <Card>
    <div className="filter-row">
      <div className="seg">{(['active', 'ideas', 'done', 'all'] as const).map(value => <button key={value} className={filter === value ? 'is-active' : ''} onClick={() => setFilter(value)}>{value}</button>)}</div>
      <input className="search-input" value={query} onChange={e => setQuery(e.target.value)} placeholder="Filter projects" aria-label="Filter projects" />
      <span className="spacer" />
      <button className="btn btn-primary" onClick={onNew}><Plus size={15} /> New project</button>
    </div>
    {shown.length ? <div className="project-list">{[...shown].sort((a, b) => (order[a.status] ?? 5) - (order[b.status] ?? 5) || a.title.localeCompare(b.title)).map(project =>
      <button key={project.id} className="project-row2" onClick={() => onOpen(project.id)}>
        <span><b>{project.title}</b><span className="sub">{[project.status, goalTitle(project.goal_id), project.deadline && `due ${shortDate(project.deadline)}`].filter(Boolean).join(' · ')}</span></span>
        <span className="hide-sm"><Progress value={project.progress} /></span>
        <span style={{ justifySelf: 'end' }}>{project.status === 'blocked' ? <span className="chip ember">blocked</span> : <span className={'chip' + (['high', 'main'].includes(project.priority) ? ' flame' : '')}>{priorityLabel(project.priority)}</span>}</span>
      </button>)}</div> : <Empty title="No projects here">{filter === 'active' ? 'Start one, or ask Eleanor to help scope it.' : 'Try another filter.'}</Empty>}
  </Card>;
}

function GoalsTab({ goals, onEdit, onNew, onOpenProject }: { goals: Goal[]; onEdit: (goal: Goal) => void; onNew: () => void; onOpenProject: (id: number) => void }) {
  return <div className="stack">
    <div className="row"><p className="muted" style={{ flex: 1 }}>Goals give the crew a reason behind every recommendation. Link projects to them from each project's settings.</p>
      <button className="btn btn-primary" onClick={onNew}><Plus size={15} /> New goal</button></div>
    {goals.length ? <div className="grid-2">{goals.map(goal => <Card key={goal.id} kicker={`${goal.area}${goal.target_date ? ` · by ${shortDate(goal.target_date)}` : ''}`}
      title={<><Target size={15} style={{ color: 'var(--gold)', verticalAlign: -2, marginRight: 6 }} />{goal.title}</>}
      action={<button className="btn btn-quiet btn-sm" onClick={() => onEdit(goal)}>Edit</button>}>
      {goal.why && <p className="muted" style={{ marginBottom: 12 }}>{goal.why}</p>}
      {goal.progress_percent !== null && <><Progress value={goal.progress_percent} tone="gold" />
        <p className="meta" style={{ marginTop: 6 }}>{goal.target_value ? `${goal.tracks === 'monthly_income' ? '$' : ''}${Math.round(goal.current_value || 0).toLocaleString()} of ${goal.tracks === 'monthly_income' ? '$' : ''}${goal.target_value.toLocaleString()}${goal.metric_label ? ` ${goal.metric_label}` : goal.tracks === 'monthly_income' ? ' per month' : ''}` : `${goal.progress_percent}% across linked projects`}</p></>}
      <div className="list" style={{ marginTop: 10 }}>{goal.projects.map(project => <button key={project.id} className="list-row" onClick={() => onOpenProject(project.id)}>
        <span className="grow">{project.title}<span className="sub">{project.status}</span></span><span className="meta">{project.progress}%</span></button>)}
        {!goal.projects.length && <span className="meta">No projects linked yet.</span>}</div>
      {goal.status !== 'active' && <span className="chip" style={{ marginTop: 10 }}>{goal.status}</span>}
    </Card>)}</div> : <Card><Empty title="No goals yet">Start with one: what would make the next year a success?</Empty></Card>}
  </div>;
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
  const goals = useLoad(() => api<Goal[]>('/goals'), [projects]);
  const [editingProject, setEditingProject] = useState<Project | null | 'new'>(null);
  const [editingGoal, setEditingGoal] = useState<Goal | null | 'new'>(null);
  const viewing = projectId ? projects.find(project => project.id === projectId) : null;
  const goalList = goals.data || [];

  const editor = editingProject && <ProjectEditor project={editingProject === 'new' ? null : editingProject} goals={goalList}
    onClose={() => setEditingProject(null)} onSaved={saved => { setEditingProject(null); onChanged(); if (!saved) setProjectId(null); else if (editingProject === 'new') setProjectId(saved.id); }} />;

  if (viewing) return <>
    <ProjectDetail project={viewing} request={api} onBack={() => setProjectId(null)} onEdit={() => setEditingProject(viewing)} onChanged={onChanged} />
    {editor}
  </>;

  return <>
    <PageHead kicker="Work" title={{ projects: 'Projects', goals: 'Goals', plan: 'Plan', calendar: 'Calendar', money: 'Money', path: 'Path to leaving' }[tab]}
      intro={{ projects: 'Everything you are making, and what is next on each.', goals: 'What the work is for.', plan: 'Turn open tasks into time on the calendar.',
        calendar: 'Your synced calendar and proposed work blocks.', money: 'What has come in, what is owed, and where you stand against your target.', path: 'How close you are to leaving the day job, and what would get you there fastest.' }[tab]} />
    <Tabs value={tab} onChange={setTab} options={[
      { value: 'projects', label: 'Projects' }, { value: 'goals', label: 'Goals' }, { value: 'plan', label: 'Plan week' },
      { value: 'calendar', label: 'Calendar' }, { value: 'money', label: 'Money' }, { value: 'path', label: 'Path' }]} />
    {tab === 'projects' && <ProjectsTab projects={projects} goals={goalList} onOpen={setProjectId} onNew={() => setEditingProject('new')} />}
    {tab === 'goals' && (goals.loading && !goals.data ? <Card><Skeleton /></Card> :
      <GoalsTab goals={goalList} onEdit={setEditingGoal} onNew={() => setEditingGoal('new')} onOpenProject={setProjectId} />)}
    {tab === 'plan' && <PlanTab onOpenProject={setProjectId} />}
    {tab === 'calendar' && <CalendarPage projects={projects} request={api} />}
    {tab === 'money' && <MoneyPage projects={projects} />}
    {tab === 'path' && <PathPage onOpenProject={setProjectId} onOpenOpportunities={onOpenOpportunities} onOpenMoney={() => setTab('money')} />}
    {editor}
    {editingGoal && <GoalEditor goal={editingGoal === 'new' ? null : editingGoal} onClose={() => setEditingGoal(null)} onSaved={() => { setEditingGoal(null); void goals.reload(); onChanged(); }} />}
  </>;
}

