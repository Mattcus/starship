import React, { useState } from 'react';
import { Check, ClipboardCopy, Sparkles } from 'lucide-react';
import { Request } from './lib/api';

type PackItem = { id: number; title: string; type: string; status: 'ready' | 'draft' | 'needs_you'; answer: string; note: string; done: boolean };
type Pack = { summary: string; how_to_apply: string; check_first: string[]; items: PackItem[]; source_read: boolean };
type Holder = { id?: number; application_pack?: string; pipeline_stage?: string };

const LABEL = { ready: ['Ready', 'teal'], draft: ['Draft', 'gold'], needs_you: ['Needs you', 'ember'] } as const;

function parse(value?: string): Pack | null {
  if (!value) return null;
  try { return JSON.parse(value) as Pack; } catch { return null; }
}

export default function ApplicationPack<T extends Holder>({ opportunity, request, onChange, onApplied }: { opportunity: T; request: Request; onChange: (next: T) => void; onApplied: () => void }) {
  const pack = parse(opportunity.application_pack);
  const [building, setBuilding] = useState(false);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState<number | null>(null);
  async function build() {
    if (pack && !window.confirm('Build it again? This replaces the current answers, including any edits.')) return;
    setBuilding(true); setError('');
    try { onChange(await request<T>(`/opportunities/${opportunity.id}/pack`, { method: 'POST' })); }
    catch (e) { setError((e as Error).message); } finally { setBuilding(false); }
  }
  function local(next: Pack) { onChange({ ...opportunity, application_pack: JSON.stringify(next) }); }
  async function store(next: Pack) {
    try { await request(`/opportunities/${opportunity.id}`, { method: 'PATCH', body: JSON.stringify({ application_pack: JSON.stringify(next) }) }); }
    catch (e) { setError((e as Error).message); }
  }
  const change = (item: PackItem, changes: Partial<PackItem>) => pack && { ...pack, items: pack.items.map(row => row.id === item.id ? { ...row, ...changes } : row) };
  async function copy(item: PackItem) {
    try { await navigator.clipboard.writeText(item.answer); setCopied(item.id); window.setTimeout(() => setCopied(null), 1500); } catch { setError("Couldn't copy. Select the text and copy it instead."); }
  }
  if (!pack) return <div className="span-two pack-start">
    <div><b>Let the crew start the application</b><p className="muted">It reads the listing, works out what's being asked for and drafts what it can from your profile and credits. You'll see exactly what's left for you.</p></div>
    <button type="button" className="primary" disabled={building} onClick={build}><Sparkles size={13} /> {building ? 'Reading the listing…' : 'Build my application'}</button>
    {error && <div className="form-error">{error}</div>}
  </div>;
  const left = pack.items.filter(item => !item.done).length;
  return <div className="span-two pack">
    <div className="pack-head"><div><span className="eyebrow">YOUR APPLICATION</span><b>{left ? `${left} of ${pack.items.length} still to do` : 'Everything is ticked off'}</b></div>
      <div className="draft-actions"><button type="button" className="secondary" disabled={building} onClick={build}>{building ? 'Rebuilding…' : 'Rebuild'}</button>
        {opportunity.pipeline_stage !== 'applied' && <button type="button" className="primary" onClick={onApplied}><Check size={13} /> I've applied</button>}</div></div>
    {pack.summary && <p>{pack.summary}</p>}
    {!pack.source_read && <p className="draft-warning">The listing couldn't be read, so this is based on the saved description and may be missing what they actually ask for. Check the source.</p>}
    {pack.how_to_apply && <p className="muted"><b>How to apply:</b> {pack.how_to_apply}</p>}
    {pack.check_first.length > 0 && <div className="pack-check"><b>Check first</b><ul>{pack.check_first.map(line => <li key={line}>{line}</li>)}</ul></div>}
    {pack.items.map(item => <div className={'pack-item' + (item.done ? ' is-done' : '')} key={item.id}>
      <div className="pack-item-head">
        <label className="check-label"><input type="checkbox" checked={item.done} onChange={e => { const next = change(item, { done: e.target.checked }); if (next) { local(next); void store(next); } }} /> <b>{item.title}</b></label>
        <span className={`chip ${LABEL[item.status][1]}`}>{LABEL[item.status][0]}</span>
      </div>
      {item.note && <p className="meta">{item.note}</p>}
      {item.answer || item.type === 'question' ? <textarea rows={Math.min(8, Math.max(2, Math.ceil(item.answer.length / 80)))} value={item.answer} placeholder="Your answer" aria-label={item.title}
        onChange={e => { const next = change(item, { answer: e.target.value }); if (next) local(next); }} onBlur={() => void store(pack)} /> : null}
      {item.answer && <button type="button" className="secondary pack-copy" onClick={() => void copy(item)}><ClipboardCopy size={12} /> {copied === item.id ? 'Copied' : 'Copy'}</button>}
    </div>)}
    {error && <div className="form-error">{error}</div>}
    <small className="draft-warning">Check every draft before you use it. Starship never submits anything for you.</small>
  </div>;
}
