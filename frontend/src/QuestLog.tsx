import React, { useMemo, useState } from 'react';
import { ChevronRight, Crosshair, Plus } from 'lucide-react';
import { api, post, QuestRow } from './lib/api';
import { Card, Empty, Notice, Progress, Skeleton, useLoad } from './components/ui';

type Filter = 'going' | 'ideas' | 'finished' | 'all';
const FINISHED = ['done', 'archived'];

export function ActiveToggle({ quest, onChanged, large }: { quest: { id: number; quest_active?: boolean; title: string }; onChanged: () => void; large?: boolean }) {
  const [busy, setBusy] = useState(false);
  async function toggle(event: React.MouseEvent) {
    event.stopPropagation();
    setBusy(true);
    try { await post(`/quests/${quest.id}/active`, { active: !quest.quest_active }); onChanged(); } finally { setBusy(false); }
  }
  return <button className={'active-toggle' + (quest.quest_active ? ' is-on' : '') + (large ? ' is-large' : '')} disabled={busy} onClick={toggle}
    aria-pressed={!!quest.quest_active} aria-label={`${quest.quest_active ? 'Stop tracking' : 'Make active'}: ${quest.title}`}>
    <Crosshair size={large ? 16 : 14} />{large ? (quest.quest_active ? 'Active quest' : 'Make active') : quest.quest_active ? 'Active' : 'Track'}</button>;
}

function QuestCard({ quest, byId, depth, open, setOpen, onOpen, onChanged }: {
  quest: QuestRow; byId: Map<number, QuestRow>; depth: number; open: Set<number>; setOpen: (id: number) => void; onOpen: (id: number) => void; onChanged: () => void;
}) {
  const children = quest.sub_quests.map(id => byId.get(id)).filter((row): row is QuestRow => !!row);
  const expanded = open.has(quest.id);
  const finished = FINISHED.includes(quest.status);
  return <div className="quest-branch" style={{ '--depth': depth } as React.CSSProperties}>
    <div className={'quest-card' + (quest.quest_active ? ' is-active' : '') + (finished ? ' is-finished' : '')} role="button" tabIndex={0}
      onClick={() => onOpen(quest.id)} onKeyDown={event => { if (event.key === 'Enter') onOpen(quest.id); }}>
      {children.length > 0 ? <button className={'quest-expand' + (expanded ? ' is-open' : '')} aria-label={expanded ? 'Hide sub-quests' : 'Show sub-quests'}
        onClick={event => { event.stopPropagation(); setOpen(quest.id); }}><ChevronRight size={16} /></button> : <span className="quest-expand-spacer" />}
      <div className="quest-card-body">
        <div className="quest-card-title"><b>{quest.title}</b>
          <span className={'chip' + (quest.quest_type === 'main' ? ' gold' : '')}>{quest.quest_type === 'main' ? 'Main' : 'Side'}</span>
          {finished && <span className="chip">Finished</span>}{quest.status === 'idea' && <span className="chip">Idea</span>}</div>
        <span className="quest-objective">{quest.objective ? <>{quest.objective.title}{quest.objective.quest_id !== quest.id && <span className="meta"> · {quest.objective.quest_title}</span>}</>
          : finished ? 'Complete' : 'No missions yet'}</span>
        <Progress value={quest.progress_inside} tone={quest.quest_type === 'main' ? 'gold' : 'flame'} />
      </div>
      {!finished && <ActiveToggle quest={quest} onChanged={onChanged} />}
    </div>
    {expanded && children.length > 0 && <div className="quest-children">{children.map(child =>
      <QuestCard key={child.id} quest={child} byId={byId} depth={depth + 1} open={open} setOpen={setOpen} onOpen={onOpen} onChanged={onChanged} />)}</div>}
  </div>;
}

/** Every quest, main ones first, with sub-quests folded inside their parents. */
export default function QuestLog({ onOpen, onNew, refreshKey }: { onOpen: (id: number) => void; onNew: () => void; refreshKey: unknown }) {
  const { data, error, loading, reload } = useLoad(() => api<QuestRow[]>('/quests'), [refreshKey]);
  const [filter, setFilter] = useState<Filter>('going');
  const [open, setOpenState] = useState<Set<number>>(new Set());
  const byId = useMemo(() => new Map((data || []).map(row => [row.id, row])), [data]);
  if (loading && !data) return <Card><Skeleton lines={5} /></Card>;
  if (!data) return <Notice error>{error || 'The quest log could not load.'}</Notice>;

  const setOpen = (id: number) => setOpenState(current => { const next = new Set(current); if (next.has(id)) next.delete(id); else next.add(id); return next; });
  const fits = (row: QuestRow) => filter === 'all' || (filter === 'finished' ? FINISHED.includes(row.status) : filter === 'ideas' ? row.status === 'idea'
    : !FINISHED.includes(row.status) && row.status !== 'idea');
  // A quest shows at the top level when its parent is hidden by the filter, so nothing goes missing.
  const shown = data.filter(fits);
  const shownIds = new Set(shown.map(row => row.id));
  const tops = shown.filter(row => !row.parent_id || !shownIds.has(row.parent_id));
  const active = data.filter(row => row.active_here);
  const visible = new Map([...byId].filter(([id]) => shownIds.has(id)));
  const card = (row: QuestRow) => <QuestCard key={row.id} quest={row} byId={visible} depth={0}
    open={open} setOpen={setOpen} onOpen={onOpen} onChanged={reload} />;

  return <div className="stack">
    {active.length > 0 && <section className="quest-active-strip">
      <span className="kicker">Active</span>
      <div className="quest-active-grid">{active.map(row => <button key={row.id} className="quest-active-card" onClick={() => onOpen(row.id)}>
        <span className="meta">{row.quest_type === 'main' ? 'Main quest' : 'Side quest'}{row.path.length ? ` · ${row.path.map(p => p.title).join(' › ')}` : ''}</span>
        <b>{row.title}</b>
        <span className="quest-active-objective">{row.objective ? row.objective.title : 'Add a mission to get going'}</span>
      </button>)}</div>
    </section>}
    <Card>
      <div className="filter-row">
        <div className="seg">{([['going', 'In progress'], ['ideas', 'Ideas'], ['finished', 'Finished'], ['all', 'All']] as const).map(([value, label]) =>
          <button key={value} className={filter === value ? 'is-active' : ''} onClick={() => setFilter(value)}>{label}</button>)}</div>
        <span className="spacer" />
        <button className="btn btn-primary" onClick={onNew}><Plus size={15} /> New quest</button>
      </div>
      {tops.length ? <div className="quest-tree">
        {tops.filter(row => row.quest_type === 'main').length > 0 && <span className="kicker quest-group">Main quests</span>}
        {tops.filter(row => row.quest_type === 'main').map(card)}
        {tops.filter(row => row.quest_type !== 'main').length > 0 && <span className="kicker quest-group">Side quests</span>}
        {tops.filter(row => row.quest_type !== 'main').map(card)}
      </div> : <Empty title="Nothing here">{filter === 'going' ? 'Start a quest, or ask Eleanor to help shape one.' : 'Try another filter.'}</Empty>}
    </Card>
  </div>;
}
