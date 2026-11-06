import React, { useEffect, useState } from 'react';
import { Check } from 'lucide-react';
import { api, Project } from './lib/api';
import { Card, Notice, useLoad } from './components/ui';

type Hours = { weekday_start: string; weekday_end: string; weekends: boolean; weekend_start: string; weekend_end: string; daily_focus_minutes: number; focus_period_minutes: number };
type CalendarRow = { calendar_name: string; role: string; saved: boolean; project_id: number | null; examples: string[] };
type Rule = { id: number; title: string; important: boolean; project_id: number | null };

const ROLES = [['project', 'Project work'], ['day_job', 'Day job'], ['personal', 'Personal'], ['reminder', 'Reminders only']];

export default function ScheduleSettings() {
  const settings = useLoad(() => api<Hours>('/schedule/settings'));
  const calendars = useLoad(() => api<CalendarRow[]>('/schedule/calendars'));
  const rules = useLoad(() => api<Rule[]>('/schedule/event-rules'));
  const projects = useLoad(() => api<Project[]>('/projects'));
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
    <Card kicker="Your calendars" title="What each calendar is for">
      <p className="muted" style={{ marginBottom: 10 }}>Project work can count towards a project. Day job and personal events only block time. Reminders, such as putting the bins out, don't block time at all. Starship guessed these from what's on each calendar, so check they look right.</p>
      {error && <Notice error>{error}</Notice>}
      <div className="list">{(calendars.data || []).map(row => <div className="list-row calendar-role-row" key={row.calendar_name}>
        <span className="grow"><b>{row.calendar_name}</b>{!row.saved && <span className="chip gold" style={{ marginLeft: 8 }}>Starship's guess</span>}<span className="sub">{row.examples.join(' · ') || 'No events yet'}</span></span>
        <select aria-label={`Role of ${row.calendar_name}`} value={row.role} onChange={e => void saveRole(row, { role: e.target.value })}>{ROLES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
        {!row.saved && <button className="btn btn-sm" onClick={() => void saveRole(row, {})}><Check size={14} /> Looks right</button>}
        {row.role === 'project' && <select aria-label={`Project for ${row.calendar_name}`} value={row.project_id ?? ''} onChange={e => void saveRole(row, { project_id: e.target.value ? Number(e.target.value) : null })}>
          <option value="">Match by event title</option>{(projects.data || []).filter(project => project.status !== 'done').map(project => <option key={project.id} value={project.id}>{project.title}</option>)}</select>}
      </div>)}</div>
      {(rules.data || []).length > 0 && <div style={{ marginTop: 14 }}><span className="kicker">Events you've set a rule for</span>
        <div className="list">{(rules.data || []).map(rule => <div className="list-row" key={rule.id}>
          <span className="grow">{rule.title}<span className="sub">{[rule.important && 'Worth preparing for', rule.project_id && (projects.data || []).find(project => project.id === rule.project_id)?.title].filter(Boolean).join(' · ')}</span></span>
          <button className="btn btn-quiet btn-sm" onClick={() => void forget(rule)}>Remove</button></div>)}</div></div>}
      <p className="meta" style={{ marginTop: 10 }}>To mark an event as worth preparing for, or link it to a project, tap it in Work → Calendar.</p>
    </Card>
  </>;
}
