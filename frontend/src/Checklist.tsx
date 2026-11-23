import React, { useState } from 'react';
import { ArrowUpRight, ChevronRight, ClipboardCheck } from 'lucide-react';
import { api, post } from './lib/api';
import { Card, Notice, useLoad } from './components/ui';

type Target = { label: string; section: 'Work' | 'Opportunities' | 'Inbox' | 'Settings'; tab: string; project_id: number | null };
type Item = { key: string; title: string; detail: string; can_ignore: boolean; action: Target; links: Target[] };
type Data = { items: Item[]; set_aside: number };

const SHOWN = 3;

export default function Checklist({ nav, collapsed }: { nav: { openProject: (id: number) => void; go: (section: Target['section'], tab?: string) => void }; collapsed?: boolean }) {
  const { data, setData } = useLoad(() => api<Data>('/checklist'));
  const [open, setOpen] = useState(false);
  const [unfolded, setUnfolded] = useState(!collapsed);
  const [error, setError] = useState('');
  if (!data || (!data.items.length && !data.set_aside)) return null;

  const follow = (target: Target) => { if (target.project_id) nav.openProject(target.project_id); else nav.go(target.section, target.tab || undefined); };
  async function act(path: string) {
    setError('');
    try { setData(await post<Data>(path)); } catch (e) { setError((e as Error).message); }
  }
  const items = open ? data.items : data.items.slice(0, SHOWN);
  // On Today it starts folded into one line, so it never crowds out the objective.
  if (!unfolded) return data.items.length ? <button className="needs-you" onClick={() => setUnfolded(true)}>
    <ClipboardCheck size={16} /><span className="grow"><b>{data.items.length} thing{data.items.length === 1 ? '' : 's'} to fill in or check</b>
    <span className="sub">{data.items[0].title}</span></span><ChevronRight size={16} /></button> : null;

  return <Card kicker="Keeping Starship accurate" title={data.items.length ? `${data.items.length} thing${data.items.length === 1 ? '' : 's'} to fill in or check` : 'All filled in'}>
    {error && <Notice error>{error}</Notice>}
    {items.length > 0 && <div className="list">{items.map(item => <div className="check-item" key={item.key}>
      <b>{item.title}</b>
      <span className="sub">{item.detail}</span>
      {item.links.length > 0 && <div className="check-links">{item.links.map(link => <button className="filter-chip" key={link.project_id} onClick={() => follow(link)}>{link.label}</button>)}</div>}
      <div className="check-actions">
        <button className="btn btn-sm" onClick={() => follow(item.action)}>{item.action.label} <ArrowUpRight size={13} /></button>
        <button className="btn btn-quiet btn-sm" onClick={() => void act(`/checklist/${item.key}/later`)}>Later</button>
        {item.can_ignore && <button className="btn btn-quiet btn-sm" onClick={() => void act(`/checklist/${item.key}/not-needed`)}>Not needed</button>}
      </div>
    </div>)}</div>}
    <div className="check-foot">
      {data.items.length > SHOWN && <button className="btn btn-quiet btn-sm" onClick={() => setOpen(!open)}>{open ? 'Show fewer' : `Show all ${data.items.length}`}</button>}
      {data.set_aside > 0 && <button className="btn btn-quiet btn-sm" onClick={() => void act('/checklist/bring-back')}>Bring back {data.set_aside} set aside</button>}
    </div>
  </Card>;
}
