import React, { useState } from 'react';
import { Check, Plus, Sparkles } from 'lucide-react';
import { api, del, money, patch, post } from './lib/api';
import { Card, Empty, Modal, Notice, Skeleton, useLoad } from './components/ui';

type Credit = { id: number; title: string; role: string; kind: string; organisation: string; year: number | null; link: string; notes: string; paid_cents: number | null; use_in_pitches: boolean };
type Draft = Partial<Omit<Credit, 'id'>> & { id?: number; paid?: string };
const KINDS = ['film', 'tv', 'theatre', 'game', 'music', 'commercial', 'other'];

function bodyOf(form: Draft) {
  return { title: form.title, role: form.role || '', kind: form.kind || 'other', organisation: form.organisation || '', year: form.year || null, link: form.link || '', notes: form.notes || '',
    paid: form.paid ? Number(form.paid.replace(/[$,\s]/g, '')) : null, use_in_pitches: form.use_in_pitches ?? true };
}

function Editor({ credit, onClose, onSaved }: { credit: Draft; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Draft>(credit);
  const [error, setError] = useState('');
  const set = (changes: Draft) => setForm(current => ({ ...current, ...changes }));
  async function save(event: React.FormEvent) {
    event.preventDefault();
    try { if (form.id) await patch(`/credits/${form.id}`, bodyOf(form)); else await post('/credits', bodyOf(form)); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  async function remove() {
    if (!form.id || !window.confirm(`Delete “${form.title}” from your credits?`)) return;
    try { await del(`/credits/${form.id}`); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={form.id ? 'Edit credit' : 'Add a credit'} kicker="Past work" onClose={onClose}>
    <form onSubmit={save}><div className="form-grid">
      <label className="span-2">Title<input required autoFocus value={form.title || ''} onChange={e => set({ title: e.target.value })} placeholder="What was the work?" /></label>
      <label>Your role<input value={form.role || ''} onChange={e => set({ role: e.target.value })} placeholder="Composer, lead actor…" /></label>
      <label>Kind<select value={form.kind || 'other'} onChange={e => set({ kind: e.target.value })}>{KINDS.map(kind => <option key={kind}>{kind}</option>)}</select></label>
      <label>Company or client<input value={form.organisation || ''} onChange={e => set({ organisation: e.target.value })} /></label>
      <label>Year<input inputMode="numeric" value={form.year ?? ''} onChange={e => set({ year: e.target.value ? Number(e.target.value) : null })} /></label>
      <label className="span-2">Link<input value={form.link || ''} onChange={e => set({ link: e.target.value })} placeholder="Reel, track, trailer or review" /></label>
      <label className="span-2">What's worth mentioning<textarea rows={3} value={form.notes || ''} onChange={e => set({ notes: e.target.value })} placeholder="Genre, mood, scale, awards, what you did" /></label>
      <label>Paid (AUD, private)<input inputMode="decimal" value={form.paid ?? ''} onChange={e => set({ paid: e.target.value })} /></label>
      <label className="check-label"><input type="checkbox" checked={form.use_in_pitches ?? true} onChange={e => set({ use_in_pitches: e.target.checked })} /> Use in pitches and applications</label>
    </div>
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions">
        {form.id && <button type="button" className="btn btn-danger" onClick={remove}>Delete</button>}
        <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary"><Check size={15} /> Save credit</button>
      </div></form>
  </Modal>;
}

function Importer({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [text, setText] = useState('');
  const [rows, setRows] = useState<Draft[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function read() {
    setBusy(true); setError('');
    try { const found = await post<Draft[]>('/credits/import', { text }); setRows(found); if (!found.length) setError("The crew couldn't find any credits in that. Try adding a little more detail."); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function saveAll() {
    setBusy(true); setError('');
    try { for (const row of rows || []) await post('/credits', bodyOf(row)); onSaved(); }
    catch (e) { setError((e as Error).message); setBusy(false); }
  }
  return <Modal title="Add from a rough list" kicker="Past work" onClose={onClose}>
    {!rows?.length ? <>
      <p className="muted" style={{ marginBottom: 10 }}>Paste a CV section or type it however it comes to mind. You'll check the results before anything is saved.</p>
      <textarea autoFocus rows={9} value={text} onChange={e => setText(e.target.value)} placeholder={'Bravado, short film, composer, 2026\nGeorgy Girl musical, lead actor, 2026…'} aria-label="Your past jobs and credits" />
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions"><button className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary" disabled={busy || text.trim().length < 3} onClick={read}><Sparkles size={14} /> {busy ? 'Reading…' : 'Read this list'}</button></div>
    </> : <>
      <div className="list">{rows.map((row, index) => <div className="list-row" key={index}>
        <span className="grow"><b>{row.title}</b><span className="sub">{[row.role, row.organisation, row.kind, row.year].filter(Boolean).join(' · ')}</span></span>
        <button className="btn btn-quiet btn-sm" onClick={() => setRows(rows.filter((_, other) => other !== index))}>Remove</button></div>)}</div>
      {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
      <div className="modal-actions"><button className="btn btn-quiet" onClick={() => setRows(null)}>Back</button><button className="btn btn-primary" disabled={busy} onClick={saveAll}><Check size={15} /> Save {rows.length} credit{rows.length === 1 ? '' : 's'}</button></div>
    </>}
  </Modal>;
}

export default function Credits() {
  const { data, error, reload } = useLoad(() => api<Credit[]>('/credits'));
  const [editing, setEditing] = useState<Draft | null>(null);
  const [importing, setImporting] = useState(false);
  const rows = data || [];
  const groups = [...new Set(rows.map(row => row.year))];
  const done = () => { setEditing(null); setImporting(false); void reload(); };
  return <Card kicker="Everything you've done, not just what's in Starship" title="Credits and past jobs"
    action={<div className="row"><button className="btn btn-sm" onClick={() => setImporting(true)}><Sparkles size={14} /> Paste a list</button><button className="btn btn-primary btn-sm" onClick={() => setEditing({ kind: 'other', use_in_pitches: true })}><Plus size={14} /> Add credit</button></div>}>
    <p className="muted" style={{ marginBottom: 10 }}>The crew uses these to judge how well an opportunity fits you, and to choose what to mention in each pitch. Amounts paid stay private and are never written into a draft.</p>
    {error && <Notice error>{error}</Notice>}
    {!data && !error ? <Skeleton /> : rows.length ? groups.map(year => <div key={year ?? 'undated'} className="credit-group">
      <span className="kicker">{year ?? 'Year not set'}</span>
      <div className="list">{rows.filter(row => row.year === year).map(row => <button key={row.id} className="list-row" onClick={() => setEditing({ ...row, paid: row.paid_cents ? String(row.paid_cents / 100) : '' })}>
        <span className="grow"><b>{row.title}</b><span className="sub">{[row.role, row.organisation, row.kind].filter(Boolean).join(' · ')}</span></span>
        {!row.use_in_pitches && <span className="chip">private</span>}{row.paid_cents ? <span className="mono">{money(row.paid_cents)}</span> : null}</button>)}</div>
    </div>) : <Empty title="No credits yet">Paste a rough list to get started quickly. Even a few lines make pitches much more specific.</Empty>}
    {editing && <Editor credit={editing} onClose={() => setEditing(null)} onSaved={done} />}
    {importing && <Importer onClose={() => setImporting(false)} onSaved={done} />}
  </Card>;
}
