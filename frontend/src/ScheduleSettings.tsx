import React, { useEffect, useState } from 'react';
import { Check } from 'lucide-react';
import { api, Project } from './lib/api';
import { Card, Notice, useLoad } from './components/ui';

type Hours = { weekday_start: string; weekday_end: string; weekends: boolean; weekend_start: string; weekend_end: string; daily_focus_minutes: number; focus_period_minutes: number };
type CalendarRow = { calendar_name: string; role: string; saved: boolean; project_id: number | null; examples: string[] };
type Rule = { id: number; title: string; important: boolean; project_id: number | null };

const ROLES = [['project', 'Project work'], ['day_job', 'Day job'], ['personal', 'Personal'], ['routine', 'Routine (sleep, meals…)'], ['reminder', 'Reminders only']];
type Source = { name: string; reading: boolean; is_starship: boolean };

export default function ScheduleSettings() {
  const settings = useLoad(() => api<Hours>('/schedule/settings'));
  const calendars = useLoad(() => api<CalendarRow[]>('/schedule/calendars'));
  const rules = useLoad(() => api<Rule[]>('/schedule/event-rules'));
  const projects = useLoad(() => api<Project[]>('/projects'));
  const sources = useLoad(() => api<{ calendars: Source[]; write: string }>('/schedule/calendar-sources'));
  const [reading, setReading] = useState<string[] | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [sourceNotice, setSourceNotice] = useState('');
  useEffect(() => { if (sources.data) setReading(sources.data.calendars.filter(row => row.reading).map(row => row.name)); }, [sources.data]);
  const readingChanged = !!sources.data && !!reading && JSON.stringify([...reading].sort()) !== JSON.stringify(sources.data.calendars.filter(row => row.reading).map(row => row.name).sort());
  async function saveSources() {
    if (!reading) return;
    setSyncing(true); setError(''); setSourceNotice('');
    try {
      const result = await api<{ events: number; calendars: CalendarRow[] }>('/schedule/calendar-sources', { method: 'PUT', body: JSON.stringify({ reading }) });
      calendars.setData(result.calendars); await sources.reload();
      setSourceNotice(`Saved and synced: ${result.events} events across the calendars you chose.`);
    } catch (e) { setError((e as Error).message); } finally { setSyncing(false); }
  }
  const [form, setForm] = useState<Hours | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  useEffect(() => { if (settings.data) setForm(settings.data); }, [settings.data]);
  const set = (changes: Partial<Hours>) => setForm(current => current && { ...current, ...changes });
  async function saveHours(event: React.FormEvent) {
    event.preventDefault(); setError(''); setNotice('');
    try { await api('/schedule/settings', { method: 'PUT', body: JSON.stringify(form) }); setNotice('Saved. Plans and free time now use these hours.'); } catch (e) { setError((e as Error).message); }
  }
  async function saveRole(row: CalendarRow, changes: Partial<CalendarRow>) {
    setError('');
    const next = { ...row, ...changes };
    try { calendars.setData(await api<CalendarRow[]>(`/schedule/calendars/${encodeURIComponent(row.calendar_name)}`, { method: 'PUT', body: JSON.stringify({ role: next.role, project_id: next.role === 'project' ? next.project_id : null }) })); }
    catch (e) { setError((e as Error).message); }
  }
  async function forget(rule: Rule) {
    try { await api('/schedule/event-rules', { method: 'POST', body: JSON.stringify({ title: rule.title, important: false, project_id: null }) }); void rules.reload(); }
    catch (e) { setError((e as Error).message); }
  }
  return <>
    <Card kicker="Your time" title="When you do creative work">
      <p className="muted" style={{ marginBottom: 12 }}>The planner only suggests time inside these hours. Your calendar decides what's actually free, so day-job shifts and rehearsals are already taken care of.</p>
      {form && <form onSubmit={saveHours}><div className="form-grid">
        <label>Weekdays from<input type="time" value={form.weekday_start} onChange={e => set({ weekday_start: e.target.value })} /></label>
        <label>Weekdays until<input type="time" value={form.weekday_end} onChange={e => set({ weekday_end: e.target.value })} /></label>
        <label className="check-label span-2"><input type="checkbox" checked={form.weekends} onChange={e => set({ weekends: e.target.checked })} /> Include weekends</label>
        {form.weekends && <><label>Weekends from<input type="time" value={form.weekend_start} onChange={e => set({ weekend_start: e.target.value })} /></label>
          <label>Weekends until<input type="time" value={form.weekend_end} onChange={e => set({ weekend_end: e.target.value })} /></label></>}
        <label>Most focused hours in a day<input type="number" min="0.5" max="12" step="0.5" value={form.daily_focus_minutes / 60} onChange={e => set({ daily_focus_minutes: Math.round(Number(e.target.value) * 60) })} /></label>
        <label>…during a main focus project<input type="number" min="0" max="12" step="0.5" value={form.focus_period_minutes / 60} onChange={e => set({ focus_period_minutes: Math.round(Number(e.target.value) * 60) })} /></label>
      </div><div className="row" style={{ marginTop: 12 }}><button className="btn"><Check size={14} /> Save hours</button>{notice && <span className="meta">{notice}</span>}</div></form>}
    </Card>
    <Card kicker="Your calendars" title="Which calendars Starship reads, and what they're for">
      <p className="muted" style={{ marginBottom: 10 }}>Tick the calendars Starship should read. <b>Project work</b> can count towards a quest. <b>Day job</b> and <b>personal</b> events block time. <b>Routine</b> is for everyday things like sleep, meals or a shower: they count when working out free time, but never become quests or tasks, never get reminders, and anything else booked at the same time simply wins. <b>Reminders</b>, like putting the bins out, don't block time at all.</p>
      {error && <Notice error>{error}</Notice>}
      {sources.error && <Notice error>{sources.error}</Notice>}
      {!sources.data && !sources.error && <p className="meta">Checking your iCloud calendars…</p>}
      <div className="list">{(sources.data?.calendars || []).map(source => {
        const row = (calendars.data || []).find(item => item.calendar_name === source.name);
        const on = !!reading?.includes(source.name);
        return <div className={'list-row calendar-role-row' + (on ? '' : ' is-off')} key={source.name}>
          <label className="check-row calendar-read" title={source.is_starship ? 'Starship always reads its own calendar' : undefined}>
            <input type="checkbox" checked={on || source.is_starship} disabled={source.is_starship || syncing}
              onChange={e => setReading(current => e.target.checked ? [...(current || []), source.name] : (current || []).filter(name => name !== source.name))} />
            <span><b>{source.name}</b>{source.is_starship && <span className="chip" style={{ marginLeft: 8 }}>Starship's own</span>}
              {row && !row.saved && on && <span className="chip gold" style={{ marginLeft: 8 }}>Starship's guess</span>}
              <span className="sub">{on ? (row?.examples.join(' · ') || 'Nothing synced yet') : 'Not read'}</span></span>
          </label>
          {on && row && <select aria-label={`Role of ${row.calendar_name}`} value={row.role} onChange={e => void saveRole(row, { role: e.target.value })}>{ROLES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>}
          {on && row && !row.saved && <button className="btn btn-sm" onClick={() => void saveRole(row, {})}><Check size={14} /> Looks right</button>}
          {on && row?.role === 'project' && <select aria-label={`Project for ${row.calendar_name}`} value={row.project_id ?? ''} onChange={e => void saveRole(row, { project_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Match by event title</option>{(projects.data || []).filter(project => project.status !== 'done').map(project => <option key={project.id} value={project.id}>{project.title}</option>)}</select>}
        </div>;
      })}</div>
      {readingChanged && <div className="row" style={{ marginTop: 12 }}><button className="btn btn-primary" disabled={syncing} onClick={() => void saveSources()}><Check size={14} /> {syncing ? 'Syncing…' : 'Save and sync'}</button>
        <span className="meta">A newly ticked calendar gets a role after its first sync.</span></div>}
      {sourceNotice && <p className="meta" style={{ marginTop: 8 }}>{sourceNotice}</p>}
      {(rules.data || []).length > 0 && <div style={{ marginTop: 14 }}><span className="kicker">Events you've set a rule for</span>
        <div className="list">{(rules.data || []).map(rule => <div className="list-row" key={rule.id}>
          <span className="grow">{rule.title}<span className="sub">{[rule.important && 'Worth preparing for', rule.project_id && (projects.data || []).find(project => project.id === rule.project_id)?.title].filter(Boolean).join(' · ')}</span></span>
          <button className="btn btn-quiet btn-sm" onClick={() => void forget(rule)}>Remove</button></div>)}</div></div>}
      <p className="meta" style={{ marginTop: 10 }}>To mark an event as worth preparing for, or link it to a project, tap it in Work → Calendar.</p>
    </Card>
  </>;
}
