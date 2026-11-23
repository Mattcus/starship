import React, { useEffect, useState } from 'react';
import { ArrowLeft, Check, ChevronDown, Circle, Pin, Plus, Sparkles, Timer, Trash2 } from 'lucide-react';
import { api, del, money, patch, post, QuestRow, Step, Task } from './lib/api';
import { Card, Empty, Notice, Progress, Skeleton } from './components/ui';
import { ActiveToggle } from './QuestLog';
import { OpportunityBrief } from './OpportunityCards';

type Receipt = { id: number; amount_cents: number; received_on: string; receipt_type: string; note: string };

const FIXED_TITLE = /^(?:opening night|closing night|(?:preview|show|performance|matinee|gig|concert|shoot day|shoot)(?: \d+)?)$/i;
const kindOf = (task: Task) => task.kind === 'fixed' || (!task.kind && FIXED_TITLE.test(task.title.trim())) ? 'fixed' : task.kind === 'ongoing' ? 'ongoing' : 'one_off';
const KIND_LABEL: Record<string, string> = { one_off: 'One-off', ongoing: 'Ongoing', fixed: 'Booked date' };
const SESSIONS = [30, 60, 120];
const hours = (minutes: number) => minutes >= 60 ? `${(minutes / 60).toFixed(minutes % 60 ? 1 : 0)}h` : `${minutes}m`;

function MissionCard({ task, steps, pinned, onChanged, onBrief }: { task: Task; steps: Step[]; pinned: boolean; onChanged: () => void; onBrief?: () => void }) {
  const [open, setOpen] = useState(false);
  const [stepTitle, setStepTitle] = useState('');
  const [error, setError] = useState('');
  const kind = kindOf(task);
  const done = task.status === 'done';
  const run = async (action: () => Promise<unknown>) => { setError(''); try { await action(); onChanged(); } catch (e) { setError((e as Error).message); } };
  const update = (changes: Partial<Task>) => run(() => patch(`/project-tasks/${task.id}`, changes));
  const stepsDone = steps.filter(step => step.done).length;
  const facts = [
    kind === 'fixed' ? (task.due_date ? `${task.due_date}${task.start_time ? ` at ${task.start_time}` : ''}` : 'Needs a date') : '',
    kind === 'ongoing' ? (task.logged_minutes ? `${hours(task.logged_minutes)} logged` : 'No sessions logged yet') : '',
    kind !== 'fixed' && task.due_date ? `Due ${task.due_date}` : '',
    steps.length ? `${stepsDone} of ${steps.length} steps` : '',
    task.status === 'in_progress' ? 'In progress' : task.status === 'blocked' ? 'Blocked' : '',
  ].filter(Boolean);
  return <article className={'mission' + (done ? ' is-done' : '') + (open ? ' is-open' : '') + (pinned ? ' is-pinned' : '')}>
    <div className="mission-head">
      <button className={'mission-check' + (done ? ' is-done' : '')} aria-label={done ? `Mark ${task.title} not done` : `Complete ${task.title}`}
        onClick={() => update({ status: done ? 'todo' : 'done' })}>{done ? <Check size={16} /> : <Circle size={16} />}</button>
      <button className="mission-title" onClick={() => setOpen(!open)} aria-expanded={open}>
        <b>{task.title}</b>
        <span className="mission-facts">{kind !== 'one_off' && <span className={'chip' + (kind === 'fixed' ? ' gold' : ' teal')}>{KIND_LABEL[kind]}</span>}
          {pinned && <span className="chip flame">Objective</span>}{onBrief && <span className="chip gold">Opportunity</span>}{facts.join(' · ')}</span>
      </button>
      <ChevronDown size={16} className="mission-caret" />
    </div>
    {steps.length > 0 && <div className="mission-steps-bar"><span style={{ width: `${(stepsDone * 100) / steps.length}%` }} /></div>}
    {open && <div className="mission-body">
      {task.description && <p className="muted">{task.description}</p>}
      {kind === 'ongoing' && !done && <div className="mission-sessions"><span className="kicker"><Timer size={12} /> Log a session</span>
        {SESSIONS.map(minutes => <button key={minutes} className="btn btn-sm" onClick={() => run(() => post(`/project-tasks/${task.id}/session`, { minutes }))}>{hours(minutes)}</button>)}
        <span className="meta">Ongoing work stays open until you tick it off.</span></div>}
      {kind !== 'fixed' && <div className="mission-step-list">
        {steps.map(step => <label key={step.id} className={'mission-step' + (step.done ? ' is-done' : '')}>
          <input type="checkbox" checked={step.done} onChange={() => run(() => patch(`/mission-steps/${step.id}`, { done: !step.done }))} />
          <span>{step.title}</span>
          <button className="icon-button" aria-label={`Remove step ${step.title}`} onClick={event => { event.preventDefault(); void run(() => del(`/mission-steps/${step.id}`)); }}><Trash2 size={13} /></button>
        </label>)}
        <form className="mission-step-add" onSubmit={event => { event.preventDefault(); if (!stepTitle.trim()) return; void run(async () => { await post(`/project-tasks/${task.id}/steps`, { title: stepTitle.trim() }); setStepTitle(''); }); }}>
          <input value={stepTitle} onChange={event => setStepTitle(event.target.value)} placeholder="Add a step…" aria-label={`Add a step to ${task.title}`} />
          <button className="btn btn-sm" disabled={!stepTitle.trim()}><Plus size={14} /></button>
        </form>
      </div>}
      <div className="mission-fields">
        <label>Type<select value={kind} onChange={event => update({ kind: event.target.value === 'one_off' ? 'work' : event.target.value })}>
          <option value="one_off">One-off: done in one go</option><option value="ongoing">Ongoing: sessions until it's finished</option><option value="fixed">Booked date: a show, shoot or booking</option></select></label>
        <label>Status<select value={task.status} onChange={event => update({ status: event.target.value })}>
          <option value="todo">To do</option><option value="in_progress">In progress</option><option value="blocked">Blocked</option><option value="done">Done</option></select></label>
        <label>{kind === 'fixed' ? 'Date' : 'Due'}<input type="date" defaultValue={task.due_date || ''} onBlur={event => { if ((event.target.value || null) !== task.due_date) void update({ due_date: event.target.value || null }); }} /></label>
        {kind === 'fixed' && <label>Starts<input type="time" defaultValue={task.start_time || ''} onBlur={event => { if (event.target.value !== (task.start_time || '')) void update({ start_time: event.target.value }); }} /></label>}
        <label>{kind === 'fixed' ? 'Length, minutes' : kind === 'ongoing' ? 'Usual session, minutes' : 'Estimate, minutes'}<input type="number" min="0" step="15" defaultValue={task.estimate_minutes ?? ''}
          onBlur={event => { const value = event.target.value ? Number(event.target.value) : null; if (value !== task.estimate_minutes) void update({ estimate_minutes: value }); }} /></label>
      </div>
      <div className="row">
        {onBrief && <button className="btn btn-sm" onClick={onBrief}><Sparkles size={14} /> Opportunity brief</button>}
        {kind !== 'fixed' && !done && <button className="btn btn-sm" onClick={() => run(() => post(`/project-tasks/${task.id}/pin`))}><Pin size={14} /> {pinned ? 'Unpin objective' : 'Make this the objective'}</button>}
        <span className="spacer" />
        <button className="btn btn-quiet btn-sm" onClick={() => { if (window.confirm(`Delete the mission “${task.title}”?`)) void run(() => del(`/project-tasks/${task.id}`)); }}><Trash2 size={14} /> Delete</button>
      </div>
      {error && <Notice error>{error}</Notice>}
    </div>}
  </article>;
}

/** One quest: its objective, sub-quests, missions with their steps, and money. */
export default function QuestPage({ questId, onBack, onOpen, onEdit, onNewSubQuest, onChanged }: {
  questId: number; onBack: () => void; onOpen: (id: number) => void; onEdit: (quest: QuestRow) => void; onNewSubQuest: (parent: QuestRow) => void; onChanged: () => void;
}) {
  const [log, setLog] = useState<QuestRow[] | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [title, setTitle] = useState('');
  const [kind, setKind] = useState('one_off');
  const [showDone, setShowDone] = useState(false);
  const [error, setError] = useState('');
  const [linked, setLinked] = useState<{ id: number; title: string; task_id: number | null; stage: string }[]>([]);
  const [brief, setBrief] = useState<number | null>(null);
  async function load() {
    try {
      const [rows, missionRows, stepRows, income, opportunities] = await Promise.all([api<QuestRow[]>('/quests'), api<Task[]>(`/projects/${questId}/tasks`), api<Step[]>(`/projects/${questId}/steps`),
        api<{ entries: Receipt[] }>(`/execution/income?project_id=${questId}`).catch(() => ({ entries: [] })),
        api<{ id: number; title: string; task_id: number | null; stage: string }[]>(`/projects/${questId}/opportunities`).catch(() => [])]);
      setLog(rows); setTasks(missionRows); setSteps(stepRows); setReceipts(Array.isArray(income.entries) ? income.entries : []); setLinked(opportunities);
    } catch (e) { setError((e as Error).message); }
  }
  useEffect(() => { void load(); }, [questId]);
  const changed = () => { void load(); onChanged(); };

  const quest = log?.find(row => row.id === questId);
  if (!log) return <Card><Skeleton lines={6} /></Card>;
  if (!quest) return <Notice error>{error || 'This quest no longer exists.'}</Notice>;
  const subQuests = quest.sub_quests.map(id => log.find(row => row.id === id)).filter((row): row is QuestRow => !!row);
  const open = tasks.filter(task => task.status !== 'done');
  const finished = tasks.filter(task => task.status === 'done');
  const objective = quest.objective;
  const earned = receipts.reduce((sum, row) => sum + row.amount_cents, 0);
  const briefFor = (task: Task) => { const found = linked.find(row => row.task_id === task.id); return found ? () => setBrief(found.id) : undefined; };

  async function addMission(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setError('');
    try { await post(`/projects/${questId}/tasks`, { title: title.trim(), description: '', kind: kind === 'one_off' ? '' : kind }); setTitle(''); changed(); }
    catch (e) { setError((e as Error).message); }
  }
  async function completeObjective() {
    if (!objective) return;
    try { await patch(`/project-tasks/${objective.mission_id}`, { status: 'done' }); changed(); } catch (e) { setError((e as Error).message); }
  }

  return <section className="quest-page">
    <nav className="quest-crumbs"><button className="btn btn-quiet btn-sm" onClick={onBack}><ArrowLeft size={14} /> Quest log</button>
      {quest.path.map(parent => <button key={parent.id} className="btn btn-quiet btn-sm" onClick={() => onOpen(parent.id)}>› {parent.title}</button>)}</nav>
    <header className={'quest-hero' + (quest.quest_type === 'main' ? ' is-main' : '')}>
      <span className="kicker">{quest.quest_type === 'main' ? 'Main quest' : 'Side quest'}{quest.status !== 'active' ? ` · ${quest.status}` : ''}</span>
      <h1>{quest.title}</h1>
      {quest.description && <p className="muted">{quest.description}</p>}
      <div className="row quest-hero-actions"><ActiveToggle quest={quest} onChanged={changed} large /><button className="btn" onClick={() => onEdit(quest)}>Edit quest</button></div>
      <div className="quest-hero-progress"><Progress value={quest.progress_inside} tone={quest.quest_type === 'main' ? 'gold' : 'flame'} />
        <span className="meta">{quest.missions_done_inside} of {quest.missions_total_inside} missions done{subQuests.length ? `, including ${subQuests.length} sub-quest${subQuests.length === 1 ? '' : 's'}` : ''}</span></div>
    </header>

    {objective && <section className="objective-banner">
      <span className="kicker">{objective.pinned ? 'Objective · pinned' : 'Objective'}{objective.quest_id !== quest.id ? ` · ${objective.quest_title}` : ''}</span>
      <h2>{objective.title}</h2>
      {(objective.detail || objective.next_step) && <p className="muted">{[objective.next_step && `Next step: ${objective.next_step}`, objective.detail].filter(Boolean).join(' · ')}</p>}
      {objective.quest_id === quest.id && (objective.kind === 'ongoing'
        ? <button className="btn btn-primary" onClick={() => post(`/project-tasks/${objective.mission_id}/session`, { minutes: 60 }).then(changed, e => setError((e as Error).message))}><Timer size={15} /> Log an hour</button>
        : <button className="btn btn-primary" onClick={completeObjective}><Check size={15} /> Mission complete</button>)}
      {objective.quest_id !== quest.id && <button className="btn" onClick={() => onOpen(objective.quest_id)}>Open {objective.quest_title}</button>}
    </section>}

    {error && <Notice error>{error}</Notice>}

    {(subQuests.length > 0 || quest.quest_type === 'main') && <Card kicker="Inside this quest" title="Sub-quests" action={<button className="btn btn-sm" onClick={() => onNewSubQuest(quest)}><Plus size={14} /> Sub-quest</button>}>
      {subQuests.length ? <div className="quest-active-grid">{subQuests.map(row => <button key={row.id} className={'quest-active-card' + (row.quest_active ? ' is-active' : '')} onClick={() => onOpen(row.id)}>
        <b>{row.title}</b><span className="quest-active-objective">{row.objective ? row.objective.title : ['done', 'archived'].includes(row.status) ? 'Complete' : 'No missions yet'}</span>
        <Progress value={row.progress_inside} /></button>)}</div>
        : <Empty title="No sub-quests yet">Break a big quest into parts, like development, networking and marketing.</Empty>}
    </Card>}

    <Card kicker="The work" title="Missions" action={subQuests.length === 0 && quest.quest_type !== 'main' ? <button className="btn btn-quiet btn-sm" onClick={() => onNewSubQuest(quest)}><Plus size={14} /> Sub-quest</button> : undefined}>
      {open.length ? <div className="mission-list">{open.map(task => <MissionCard key={task.id} task={task} steps={steps.filter(step => step.task_id === task.id)}
        pinned={quest.pinned_task_id === task.id} onChanged={changed} onBrief={briefFor(task)} />)}</div>
        : <Empty title="No open missions">{finished.length ? 'Everything here is done. Add the next mission, or mark the quest finished.' : 'Add the first mission below.'}</Empty>}
      <form className="mission-add" onSubmit={addMission}>
        <input value={title} onChange={event => setTitle(event.target.value)} placeholder="Add a mission…" aria-label="New mission" maxLength={240} />
        <select value={kind} onChange={event => setKind(event.target.value)} aria-label="Mission type">
          <option value="one_off">One-off</option><option value="ongoing">Ongoing</option><option value="fixed">Booked date</option></select>
        <button className="btn btn-primary" disabled={!title.trim()}><Plus size={15} /> Add</button>
      </form>
      {finished.length > 0 && <>
        <button className="btn btn-quiet btn-sm" style={{ marginTop: 10 }} onClick={() => setShowDone(!showDone)}>{showDone ? 'Hide' : 'Show'} {finished.length} completed</button>
        {showDone && <div className="mission-list">{finished.map(task => <MissionCard key={task.id} task={task} steps={steps.filter(step => step.task_id === task.id)} pinned={false} onChanged={changed} />)}</div>}
      </>}
    </Card>

    {linked.some(row => !row.task_id || !tasks.some(task => task.id === row.task_id)) && <Card kicker="Linked" title="Opportunities">
      <div className="list">{linked.filter(row => !row.task_id || !tasks.some(task => task.id === row.task_id)).map(row => <button key={row.id} className="list-row" onClick={() => setBrief(row.id)}>
        <span className="grow">{row.title}<span className="sub">{row.stage}</span></span><Sparkles size={14} /></button>)}</div>
    </Card>}

    {brief && <OpportunityBrief id={brief} request={api} crew={[]} quests={log} onClose={() => setBrief(null)} onChanged={changed} onOpenQuest={onOpen} />}

    <Card kicker="Money" title={quest.target_cents ? `${money(quest.earned_cents || 0)} of ${money(quest.target_cents)}${quest.target_period === 'monthly' ? ' this month' : ''}` : `${money(earned)} earned`}>
      {quest.target_cents ? <Progress value={Math.min(100, ((quest.earned_cents || 0) * 100) / quest.target_cents)} tone="gold" /> : null}
      {receipts.length ? <div className="list" style={{ marginTop: 10 }}>{receipts.map(row => <div className="list-row" key={row.id}>
        <span className="grow">{new Date(`${row.received_on}T12:00:00`).toLocaleDateString(undefined, { dateStyle: 'medium' })}<span className="sub">{row.receipt_type.replaceAll('_', ' ')}{row.note ? ` · ${row.note}` : ''}</span></span>
        <b>{money(row.amount_cents)}</b></div>)}</div>
        : <p className="meta" style={{ marginTop: 8 }}>No payments recorded for this quest yet. Add them under Work → Money, or tell the crew.{quest.target_cents ? '' : ' Set a money target in Edit quest.'}</p>}
    </Card>
  </section>;
}
