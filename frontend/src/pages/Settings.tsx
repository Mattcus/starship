import ShareSetup from '../ShareSetup';
import WidgetSetup from '../WidgetSetup';
import React, { useEffect, useState } from 'react';
import { Bell, Check, LogOut, Moon, Plus } from 'lucide-react';
import { api, colorFor, Crew, CREW_COLORS, del, patch, post } from '../lib/api';
import ScheduleSettings from '../ScheduleSettings';
import { Avatar, Card, Empty, Modal, Notice, PageHead, Tabs, useLoad } from '../components/ui';
import ActivityStatus from '../ActivityStatus';
import ModelUsage from '../ModelUsage';

export type SettingsTab = 'crew' | 'notifications' | 'system' | 'memory';
type PushStatus = { enabled: boolean; quiet_hours: string; timezone: string; max_per_day: number; devices: number; configured: boolean; public_key: string };
type Memory = { id: number; category: string; content: string; importance: number; created_at: string };

const blankCrew = (): Partial<Crew> => ({ name: '', role: '', personality: '', description: '', avatar: '', backend: 'ollama', model_name: '', active: true, check_in_style: 'balanced', check_in_frequency: 'daily', quiet_hours: '22:00-08:00' });
const decodeKey = (value: string) => { const padded = value + '='.repeat((4 - value.length % 4) % 4); const raw = atob(padded.replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from(raw, c => c.charCodeAt(0)); };

function CrewEditor({ member, onClose, onSaved }: { member: Crew | null; onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState<Partial<Crew>>(member ? { ...member } : blankCrew());
  const [error, setError] = useState('');
  const set = (changes: Partial<Crew>) => setForm(current => ({ ...current, ...changes }));
  async function save(event: React.FormEvent) {
    event.preventDefault();
    try { if (member) await patch(`/crew/${member.id}`, form); else await post('/crew', form); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  async function remove() {
    if (!member || !window.confirm(`Remove ${member.name} from the crew? Their private chat history is deleted too.`)) return;
    try { await del(`/crew/${member.id}`); onSaved(); } catch (e) { setError((e as Error).message); }
  }
  return <Modal title={member ? `${member.name}'s profile` : 'New crew member'} kicker="Crew" onClose={onClose}>
    <form onSubmit={save}><div className="form-grid">
      <div className="span-2 row" style={{ gap: 14, flexWrap: 'nowrap' }}>
        <span className="avatar" style={{ '--tint': form.color || colorFor(form.name || '?'), width: 52, height: 52, fontSize: 22 } as React.CSSProperties}>{(form.name || '?').slice(0, 1).toUpperCase()}</span>
        <div className="stack" style={{ gap: 6 }}><span className="kicker">Colour</span>
          <div className="row" style={{ gap: 6 }} role="radiogroup" aria-label="Crew colour">
            {CREW_COLORS.map(color => <button type="button" key={color} role="radio" aria-checked={(form.color || '').toUpperCase() === color} aria-label={`Colour ${color}`}
              onClick={() => set({ color })} className="swatch" style={{ background: color, outline: (form.color || '').toUpperCase() === color ? '2px solid var(--text)' : 'none' }} />)}
            <label className="swatch custom" title="Choose any colour" style={{ display: 'grid' }}><input type="color" aria-label="Custom colour" value={form.color || '#FF8A24'} onChange={e => set({ color: e.target.value.toUpperCase() })} /></label>
          </div></div>
      </div>
      <label>Name<input required autoFocus value={form.name || ''} onChange={e => set({ name: e.target.value })} /></label>
      <label>Role<input value={form.role || ''} onChange={e => set({ role: e.target.value })} placeholder="e.g. Publicist" /></label>
      <label className="span-2">Remit — what they own<textarea rows={3} value={form.description || ''} onChange={e => set({ description: e.target.value })} /></label>
      <label className="span-2">Personality and voice<textarea rows={3} value={form.personality || ''} onChange={e => set({ personality: e.target.value })} placeholder="How they speak, what they notice, what they push back on" /></label>
      <label>Check-ins<select value={form.check_in_frequency} onChange={e => set({ check_in_frequency: e.target.value })}>{['daily', 'weekly', 'as needed', 'never'].map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Style<select value={form.check_in_style} onChange={e => set({ check_in_style: e.target.value })}>{['gentle', 'balanced', 'direct'].map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Quiet hours<input value={form.quiet_hours || ''} onChange={e => set({ quiet_hours: e.target.value })} placeholder="22:00-08:00" /></label>
      <label>Local model (optional)<input value={form.model_name || ''} onChange={e => set({ model_name: e.target.value })} placeholder="Uses the default" /></label>
      <label className="span-2" style={{ display: 'flex', alignItems: 'center', gap: 10 }}><input type="checkbox" checked={!!form.active} onChange={e => set({ active: e.target.checked })} /> On duty</label>
    </div>
    {error && <div style={{ marginTop: 12 }}><Notice error>{error}</Notice></div>}
    <div className="modal-actions">
      {member && <button type="button" className="btn btn-danger" onClick={remove}>Remove</button>}
      <button type="button" className="btn btn-quiet" onClick={onClose}>Cancel</button>
      <button className="btn btn-primary"><Check size={15} /> Save</button>
    </div></form>
  </Modal>;
}

function Notifications() {
  const { data, reload, error } = useLoad(() => api<PushStatus>('/notifications/status'));
  const [subscribed, setSubscribed] = useState(false);
  const [form, setForm] = useState({ quiet_hours: '22:00-08:00', timezone: 'Australia/Melbourne', max_per_day: 8 });
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  useEffect(() => { if (data) setForm({ quiet_hours: data.quiet_hours, timezone: data.timezone, max_per_day: data.max_per_day }); }, [data]);
  useEffect(() => { if ('serviceWorker' in navigator) navigator.serviceWorker.ready.then(r => r.pushManager.getSubscription()).then(s => setSubscribed(!!s)).catch(() => undefined); }, []);

  async function enable() {
    setBusy(true); setNotice('');
    try {
      if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) throw new Error('This browser does not support push. On iPhone, open Starship from its Home Screen icon.');
      if (await Notification.requestPermission() !== 'granted') throw new Error('Notification permission was not granted. You can change this in your device settings.');
      const status = await api<PushStatus>('/notifications/status');
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription() || await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: decodeKey(status.public_key) });
      await post('/notifications/subscribe', { subscription: subscription.toJSON() });
      setSubscribed(true); setNotice('Push is connected. Send a test to check this device.'); await reload();
    } catch (e) { setNotice((e as Error).message); } finally { setBusy(false); }
  }
  async function disconnect() {
    setBusy(true);
    try { const registration = await navigator.serviceWorker.ready; const subscription = await registration.pushManager.getSubscription();
      if (subscription) { await api('/notifications/subscribe', { method: 'DELETE', body: JSON.stringify({ subscription: subscription.toJSON() }) }); await subscription.unsubscribe(); }
      setSubscribed(false); setNotice('This device is disconnected.'); await reload(); } catch (e) { setNotice((e as Error).message); } finally { setBusy(false); }
  }
  async function test() {
    setBusy(true);
    try { const result = await post<{ delivered: number; error?: string | null }>('/notifications/test'); setNotice(result.delivered ? 'Test sent. Check your device.' : result.error || 'Push could not reach this device.'); }
    catch (e) { setNotice((e as Error).message); } finally { setBusy(false); }
  }
  async function save(event: React.FormEvent) {
    event.preventDefault();
    try { await patch('/notifications/settings', form); setNotice('Preferences saved.'); await reload(); } catch (e) { setNotice((e as Error).message); }
  }
  return <div className="grid-2" style={{ alignItems: 'start' }}>
    <Card kicker="This device" title="Push notifications">
      {error && <Notice error>{error}</Notice>}{notice && <Notice>{notice}</Notice>}
      <p className="muted">{data?.devices ? `${data.devices} device${data.devices === 1 ? '' : 's'} connected.` : 'No devices connected.'} On iPhone, use the Home Screen app over your HTTPS Tailscale address.</p>
      <div className="row" style={{ marginTop: 14 }}>{subscribed ? <><button className="btn btn-primary" disabled={busy} onClick={test}><Bell size={15} /> Send test</button>
        <button className="btn" disabled={busy} onClick={disconnect}>Disconnect</button></> : <button className="btn btn-primary" disabled={busy} onClick={enable}><Bell size={15} /> Enable on this device</button>}</div>
    </Card>
    <ShareSetup />
    <WidgetSetup />
    <Card kicker="Keep it calm" title="Limits">
      <form onSubmit={save} className="stack" style={{ gap: 12 }}>
        <label>Quiet hours<input value={form.quiet_hours} onChange={e => setForm({ ...form, quiet_hours: e.target.value })} placeholder="22:00-08:00" /></label>
        <label>Timezone<input value={form.timezone} onChange={e => setForm({ ...form, timezone: e.target.value })} /></label>
        <label>Most reminders per day<input type="number" min={1} max={20} value={form.max_per_day} onChange={e => setForm({ ...form, max_per_day: Number(e.target.value) })} /></label>
        <button className="btn"><Moon size={15} /> Save limits</button>
      </form>
    </Card>
  </div>;
}

export default function Settings({ tab, setTab, crew, onChanged, onSignOut, onOpenChat, goInbox, goOpportunities, goCalendar }: {
  tab: SettingsTab; setTab: (tab: SettingsTab) => void; crew: Crew[]; onChanged: () => void; onSignOut: () => void;
  onOpenChat: (memberId: number) => void; goInbox: () => void; goOpportunities: () => void; goCalendar: () => void;
}) {
  const [editing, setEditing] = useState<Crew | null | 'new'>(null);
  const memories = useLoad(() => tab === 'memory' ? api<Memory[]>('/memories') : Promise.resolve([] as Memory[]), [tab]);
  return <>
    <PageHead kicker="Settings" title="Settings">
      <button className="btn btn-quiet" onClick={onSignOut}><LogOut size={15} /> Sign out</button>
    </PageHead>
    <Tabs value={tab} onChange={setTab} options={[{ value: 'crew', label: 'Crew' }, { value: 'notifications', label: 'Notifications' }, { value: 'system', label: 'System & AI' }, { value: 'memory', label: 'Memory' }]} />
    {tab === 'crew' && <div className="stack">
      <div className="row"><p className="muted" style={{ flex: 1 }}>Your crew works in the background between conversations. Their remit and voice shape every check-in.</p>
        <button className="btn btn-primary" onClick={() => setEditing('new')}><Plus size={15} /> Add crew member</button></div>
      <div className="grid-2">{crew.map(member => <Card key={member.id}>
        <div className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap' }}>
          <Avatar name={member.name} crew={crew} />
          <div style={{ flex: 1 }}><b>{member.name}</b> {!member.active && <span className="chip">off duty</span>}<p className="muted" style={{ fontSize: 14 }}>{member.role}</p></div>
        </div>
        <p style={{ marginTop: 10, fontSize: 14, color: 'var(--text-2)' }}>{member.description}</p>
        <p className="meta" style={{ marginTop: 8 }}>Check-ins: {member.check_in_frequency} · quiet {member.quiet_hours}</p>
        <div className="row" style={{ marginTop: 12 }}><button className="btn btn-sm" onClick={() => onOpenChat(member.id)}>Message</button><button className="btn btn-quiet btn-sm" onClick={() => setEditing(member)}>Edit profile</button></div>
      </Card>)}</div>
    </div>}
    {tab === 'notifications' && <Notifications />}
    {tab === 'system' && <div className="stack">
      <ActivityStatus request={api} onCalendar={goCalendar} onOpportunities={goOpportunities} onInbox={goInbox} />
      <ScheduleSettings />
      <ModelUsage request={api} />
    </div>}
    {tab === 'memory' && <Card kicker="Background context" title="Memory archive">
      <p className="muted" style={{ marginBottom: 10 }}>The crew recalls the memories most relevant to each conversation. Current project records always take priority.</p>
      {(memories.data || []).length ? <div className="list">{memories.data!.map(memory => <div className="list-row" key={memory.id}>
        <span className="grow">{memory.content}<span className="sub">{memory.category.replaceAll('_', ' ')} · importance {memory.importance}</span></span></div>)}</div>
        : <Empty title="No saved memories" />}
    </Card>}
    {editing && <CrewEditor member={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />}
  </>;
}
