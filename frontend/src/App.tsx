import React, { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { Briefcase, CircleHelp, Compass, Flame, Inbox as InboxIcon, MessagesSquare, Search, Settings as SettingsIcon, Sparkles } from 'lucide-react';
import { api, Counts, Crew, post, Project, SignInRequired, Unreachable } from './lib/api';
import { Modal, Skeleton } from './components/ui';
import Today from './pages/Today';
import QuickSheet from './QuickSheet';
import type { WorkTab } from './pages/Work';
import type { InboxTab } from './pages/Inbox';
import type { SettingsTab } from './pages/Settings';

// Each section downloads only when it is first opened.
const Chat = lazy(() => import('./pages/Chat'));
const Work = lazy(() => import('./pages/Work'));
const Inbox = lazy(() => import('./pages/Inbox'));
const Settings = lazy(() => import('./pages/Settings'));
const OpportunityPage = lazy(() => import('./Opportunities'));

type Section = 'Today' | 'Chat' | 'Work' | 'Opportunities' | 'Inbox' | 'Settings';
type Route = { section: Section; workTab: WorkTab; projectId: number | null; chatKey: string; inboxTab: InboxTab; settingsTab: SettingsTab; opportunityTab: string };
type SearchResult = { type: string; id: number; title: string; detail: string; project_id?: number; conversation?: string };

const DEFAULT_ROUTE: Route = { section: 'Today', workTab: 'projects', projectId: null, chatKey: 'main', inboxTab: 'all', settingsTab: 'crew', opportunityTab: '' };

/** Read deep links, including the older section names used by saved push notifications. */
function routeFromUrl(): Route {
  const params = new URLSearchParams(location.search);
  const section = params.get('section') || '';
  const member = Number(params.get('member'));
  const project = Number(params.get('project'));
  const route = { ...DEFAULT_ROUTE };
  if (params.get('share_url') || params.get('share_text')) return { ...route, section: 'Opportunities' };
  if (Number.isInteger(project) && project > 0) return { ...route, section: 'Work', projectId: project };
  if (member > 0 && ['Chat', 'Crew', ''].includes(section)) return { ...route, section: 'Chat', chatKey: `member-${member}` };
  const legacy: Record<string, Partial<Route>> = {
    'Team Chat': { section: 'Chat' }, Chat: { section: 'Chat' }, Crew: { section: 'Settings', settingsTab: 'crew' },
    Projects: { section: 'Work' }, Work: { section: 'Work' }, Calendar: { section: 'Work', workTab: 'calendar' },
    'Life Progress': { section: 'Work', workTab: 'money' }, Opportunities: { section: 'Opportunities' }, Week: { section: 'Inbox', inboxTab: 'week' },
    Meetings: { section: 'Inbox' }, Inbox: { section: 'Inbox' }, Briefings: { section: 'Inbox', inboxTab: 'briefings' },
    Memories: { section: 'Settings', settingsTab: 'memory' }, Settings: { section: 'Settings' },
  };
  return { ...route, ...(legacy[section] || {}) };
}

/** What another app shared to Starship, read once when it opens. */
function sharedFromUrl() {
  const params = new URLSearchParams(location.search);
  const url = params.get('share_url') || '';
  const text = [params.get('share_title'), params.get('share_text')].filter(Boolean).join('\n');
  return url || text ? { url, text } : null;
}

function urlFor(route: Route) {
  const params = new URLSearchParams();
  if (route.section !== 'Today') params.set('section', route.section);
  if (route.section === 'Work' && route.projectId) params.set('project', String(route.projectId));
  if (route.section === 'Chat' && route.chatKey.startsWith('member-')) params.set('member', route.chatKey.slice(7));
  const query = params.toString();
  return query ? `/?${query}` : '/';
}

function SignIn({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    try { await post('/login', { password }); onDone(); } catch (e) { setError((e as Error).message); }
  }
  return <main className="signin"><form className="card" onSubmit={submit}>
    <div className="sidebar-brand" style={{ padding: 0 }}><span className="mark"><Flame size={18} /></span><div><b>STARSHIP</b><span>FLAMMINGTON STUDIOS</span></div></div>
    <label>Password<input type="password" autoFocus autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} /></label>
    {error && <div className="notice error">{error}</div>}
    <button className="btn btn-primary">Sign in</button>
  </form></main>;
}

const RETRY_SECONDS = 10;

/** Moving between sections cross-fades and slides, where the browser supports it. */
function transition(update: () => void) {
  const start = (document as Document & { startViewTransition?: (callback: () => void) => unknown }).startViewTransition;
  if (!start || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { update(); return; }
  start.call(document, () => flushSync(update));
}

function Offline({ onRetry }: { onRetry: () => void }) {
  useEffect(() => {
    const timer = window.setInterval(onRetry, RETRY_SECONDS * 1000);
    const onOnline = () => onRetry();
    window.addEventListener('online', onOnline);
    return () => { window.clearInterval(timer); window.removeEventListener('online', onOnline); };
  }, [onRetry]);
  return <main className="signin"><div className="card offline-card">
    <div className="sidebar-brand" style={{ padding: 0 }}><span className="mark"><Flame size={18} /></span><div><b>STARSHIP</b><span>FLAMMINGTON STUDIOS</span></div></div>
    <h2>Can't reach Starship</h2>
    <p className="muted">Starship runs on your Mac, and it isn't answering. Check that the Mac is on and awake, that Tailscale is connected on both devices, and that the flame in the Mac's menu bar is filled in.</p>
    <p className="meta">Trying again every {RETRY_SECONDS} seconds.</p>
    <button className="btn btn-primary" onClick={onRetry}>Try now</button>
  </div></main>;
}

function SearchOverlay({ onClose, onPick }: { onClose: () => void; onPick: (result: SearchResult) => void }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (query.trim().length < 2) { setResults([]); return; }
    const timer = window.setTimeout(() => {
      api<{ results: SearchResult[] }>(`/search?q=${encodeURIComponent(query.trim())}`).then(data => { setResults(data.results); setIndex(0); }).catch(() => setResults([]));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [query]);
  return <div className="scrim" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="modal search-panel" role="dialog" aria-label="Search">
      <input autoFocus value={query} placeholder="Search projects, tasks, goals, opportunities, chats…" onChange={e => setQuery(e.target.value)}
        onKeyDown={event => {
          if (event.key === 'Escape') onClose();
          if (event.key === 'ArrowDown') { event.preventDefault(); setIndex(i => Math.min(i + 1, results.length - 1)); }
          if (event.key === 'ArrowUp') { event.preventDefault(); setIndex(i => Math.max(i - 1, 0)); }
          if (event.key === 'Enter' && results[index]) onPick(results[index]);
        }} />
      <div className="search-results">
        {results.map((result, i) => <button key={`${result.type}-${result.id}`} className={i === index ? 'is-active' : ''} onMouseEnter={() => setIndex(i)} onClick={() => onPick(result)}>
          <span className="chip">{result.type}</span><span style={{ minWidth: 0 }}><b>{result.title}</b><span className="sub">{result.detail}</span></span></button>)}
        {query.trim().length >= 2 && !results.length && <p className="meta" style={{ padding: 12 }}>No matches.</p>}
        {query.trim().length < 2 && <p className="meta" style={{ padding: 12 }}>Type at least two letters. Every chat message is searchable.</p>}
      </div>
    </div>
  </div>;
}

function Help({ onClose }: { onClose: () => void }) {
  return <Modal title="How Starship works" kicker="Help" onClose={onClose}>
    <div className="stack" style={{ gap: 12, fontSize: 14, color: 'var(--text-2)' }}>
      <p><b>Today</b> leads with your current objective: the next mission in your active quests. Complete it, or log a session on ongoing work, and the next one lands. Below are your other active quests, what's coming up, anything Starship needs from you, and your income.</p>
      <p><b>Quests</b> live in Work. A quest can hold sub-quests and missions; missions are what you actually do, and can be one-off, ongoing (worked on in sessions until finished) or a booked date like a show. Steps are an optional checklist inside a mission. Mark the quests you're focused on as active.</p>
      <p><b>Chat</b> has Main Chat for the whole crew plus a private tab for each member. Crew members message you there on their own: morning and evening check-ins, follow-ups on applications, invoices and contacts. If a conversation needs a teammate, they'll propose moving it to Main Chat.</p>
      <p><b>Work</b> holds the quest log, the week planner, your calendar and money. <b>Plan my week</b> fits missions into free time and waits for your approval before anything reaches iCloud.</p>
      <p>Today also lists anything Starship still needs from you, such as a project with no tasks or a calendar it had to guess. Each one links to where you fix it, and disappears once you have. <b>Later</b> hides one for a week; <b>Not needed</b> stops it asking unless something new comes up.</p>
      <p><b>Inbox</b> collects reminders, discoveries, meetings and briefings. Anything the crew proposes waits for your approval.</p>
      <p>Press <span className="mono">/</span> or <span className="mono">⌘K</span> anywhere to search.</p>
    </div>
  </Modal>;
}

const NAV: { section: Section; label: string; Icon: typeof Compass }[] = [
  { section: 'Today', label: 'Today', Icon: Compass },
  { section: 'Chat', label: 'Chat', Icon: MessagesSquare },
  { section: 'Work', label: 'Work', Icon: Briefcase },
  { section: 'Opportunities', label: 'Opportunities', Icon: Sparkles },
  { section: 'Inbox', label: 'Inbox', Icon: InboxIcon },
];

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [route, setRoute] = useState<Route>(routeFromUrl);
  const [shared] = useState(sharedFromUrl);
  const [quickId, setQuickId] = useState(() => Number(new URLSearchParams(location.search).get('quick')) || 0);
  const [projects, setProjects] = useState<Project[]>([]);
  const [crew, setCrew] = useState<Crew[]>([]);
  const [counts, setCounts] = useState<Counts>({ inbox_unread: 0, chat_unread: 0, approvals_pending: 0 });
  const [health, setHealth] = useState<{ level: 'ok' | 'warn' | 'bad'; label: string }>({ level: 'ok', label: 'All systems normal' });
  const [searching, setSearching] = useState(false);
  const [helping, setHelping] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const first = useRef(true);

  const handle = useCallback((error: unknown) => {
    if (error instanceof SignInRequired) setAuthenticated(false);
    if (error instanceof Unreachable) setUnreachable(true);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [projectRows, crewRows, countRows] = await Promise.all([api<Project[]>('/projects'), api<Crew[]>('/crew'), api<Counts>('/counts')]);
      setProjects(projectRows); setCrew(crewRows); setCounts(countRows); setAuthenticated(true); setUnreachable(false);
    } catch (error) { handle(error); if (!(error instanceof SignInRequired) && !(error instanceof Unreachable)) setAuthenticated(true); }
  }, [handle]);

  const refreshCounts = useCallback(() => { api<Counts>('/counts').then(setCounts).catch(handle); }, [handle]);
  const onChanged = useCallback(() => { void refresh(); setRefreshKey(key => key + 1); }, [refresh]);

  useEffect(() => {
    void refresh();
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => undefined);
  }, [refresh]);

  // Badges stay current while the app is open; polling pauses in the background.
  useEffect(() => {
    if (!authenticated) return;
    const timer = window.setInterval(() => { if (document.visibilityState === 'visible') refreshCounts(); }, 30000);
    const onVisible = () => { if (document.visibilityState === 'visible') refreshCounts(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', onVisible); };
  }, [authenticated, refreshCounts]);

  // System health for the sidebar light, from the real activity endpoint.
  useEffect(() => {
    if (!authenticated) return;
    const load = () => api<{ calendar: { configured: boolean; last_sync: string | null }; opportunities: { enabled: number; errors: number } }>('/activity').then(data => {
      const stale = data.calendar.configured && (!data.calendar.last_sync || Date.now() - new Date(data.calendar.last_sync).getTime() > 36 * 3600000);
      const errors = data.opportunities.errors;
      setHealth(errors ? { level: errors > 3 ? 'bad' : 'warn', label: `${errors} source${errors === 1 ? '' : 's'} need attention` }
        : stale ? { level: 'warn', label: 'Calendar out of date' } : { level: 'ok', label: 'All systems normal' });
    }).catch(() => setHealth({ level: 'warn', label: 'Status unavailable' }));
    load();
    const timer = window.setInterval(load, 300000);
    return () => window.clearInterval(timer);
  }, [authenticated]);

  // Tell the server when this device is in the foreground, so chat replies don't also push here.
  useEffect(() => {
    if (!authenticated || !('serviceWorker' in navigator)) return;
    let disposed = false; let subscription: PushSubscription | null = null;
    const report = async (active: boolean) => {
      if (disposed) return;
      try {
        const registration = await navigator.serviceWorker.ready; subscription = await registration.pushManager.getSubscription();
        if (subscription) await api('/notifications/presence', { method: 'POST', body: JSON.stringify({ endpoint: subscription.endpoint, active }), keepalive: !active });
      } catch { /* presence is best effort */ }
    };
    const sync = () => { void report(document.visibilityState === 'visible'); };
    const pagehide = () => { if (subscription) navigator.sendBeacon('/api/notifications/presence', new Blob([JSON.stringify({ endpoint: subscription.endpoint, active: false })], { type: 'application/json' })); };
    sync();
    document.addEventListener('visibilitychange', sync);
    window.addEventListener('pagehide', pagehide);
    const heartbeat = window.setInterval(() => { if (document.visibilityState === 'visible') sync(); }, 15000);
    return () => { disposed = true; document.removeEventListener('visibilitychange', sync); window.removeEventListener('pagehide', pagehide); window.clearInterval(heartbeat); };
  }, [authenticated]);

  // Keep the address bar in step so links and push notifications land in the right place.
  useEffect(() => {
    const url = urlFor(route);
    if (first.current) { first.current = false; history.replaceState(route, '', url); return; }
    if (url !== location.pathname + location.search) history.pushState(route, '', url);
  }, [route]);
  useEffect(() => {
    const onPop = () => setRoute(routeFromUrl());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName);
      if ((event.key === 'k' && (event.metaKey || event.ctrlKey)) || (event.key === '/' && !typing)) { event.preventDefault(); setSearching(true); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const go = useCallback((section: Section, tab?: string) => {
    transition(() => setRoute(current => ({
      ...current, section,
      ...(section === 'Work' ? { workTab: (tab as WorkTab) || current.workTab, projectId: null } : {}),
      ...(section === 'Opportunities' ? { opportunityTab: tab || '' } : {}),
      ...(section === 'Inbox' && tab ? { inboxTab: tab as InboxTab } : {}),
      ...(section === 'Settings' && tab ? { settingsTab: tab as SettingsTab } : {}),
    })));
    window.scrollTo({ top: 0 });
  }, []);
  const openProject = useCallback((id: number) => { transition(() => setRoute(current => ({ ...current, section: 'Work', workTab: 'projects', projectId: id }))); window.scrollTo({ top: 0 }); }, []);
  const openChat = useCallback((memberId?: number | null, key?: string) => {
    setRoute(current => ({ ...current, section: 'Chat', chatKey: key || (memberId ? `member-${memberId}` : 'main') }));
  }, []);

  const selectChat = useCallback((key: string) => setRoute(current => current.chatKey === key ? current : { ...current, chatKey: key }), []);
  const nav = useMemo(() => ({ openProject, openChat, go, quick: setQuickId }), [openProject, openChat, go]);

  function pick(result: SearchResult) {
    setSearching(false);
    if (result.type === 'project') openProject(result.id);
    else if (result.type === 'task' && result.project_id) openProject(result.project_id);
    else if (result.type === 'goal') go('Work', 'projects');
    else if (result.type === 'opportunity' || result.type === 'contact') go('Opportunities');
    else if (result.type === 'memory') go('Settings', 'memory');
    else if (result.type === 'chat') openChat(null, result.conversation);
  }

  async function signOut() { try { await post('/logout'); } catch { /* already signed out */ } setAuthenticated(false); }

  if (unreachable) return <Offline onRetry={() => { void refresh(); }} />;
  if (authenticated === null) return <div className="signin"><span className="meta">Starting Starship…</span></div>;
  if (!authenticated) return <SignIn onDone={() => { setAuthenticated(true); void refresh(); }} />;

  const badge = (section: Section) => section === 'Chat' ? counts.chat_unread : section === 'Inbox' ? counts.inbox_unread + counts.approvals_pending : 0;
  const crumb = route.section === 'Work' ? `Work / ${route.projectId ? 'Quest' : route.workTab === 'projects' || route.workTab === 'goals' ? 'Quests' : route.workTab}` : route.section;

  return <div className="shell">
    <aside className="sidebar">
      <div className="sidebar-brand"><span className="mark"><Flame size={18} /></span><div><b>STARSHIP</b><span>FLAMMINGTON STUDIOS</span></div></div>
      {NAV.map(({ section, label, Icon }) => <button key={section} className={'nav-btn' + (route.section === section ? ' is-active' : '')} onClick={() => go(section)}>
        <Icon size={17} />{label}{badge(section) > 0 && <span className="badge">{badge(section)}</span>}</button>)}
      <div className="sidebar-foot">
        <button className={'nav-btn' + (route.section === 'Settings' ? ' is-active' : '')} onClick={() => go('Settings')}><SettingsIcon size={17} />Settings</button>
        <button className="system-status" style={{ background: 'none', border: 0, textAlign: 'left' }} onClick={() => go('Settings', 'system')}>
          <span className={'status-dot ' + (health.level === 'ok' ? '' : health.level)} />{health.label}</button>
      </div>
    </aside>
    <div className="main-col">
      <header className="appbar">
        <span className="appbar-mark"><Flame size={20} /></span>
        <span className="crumb">Starship / <b>{crumb}</b></span>
        <button className="search-trigger" onClick={() => setSearching(true)}><Search size={15} /> Search<kbd>⌘K</kbd></button>
        <button className="icon-button" aria-label="Help" onClick={() => setHelping(true)}><CircleHelp size={18} /></button>
        <button className="icon-button" aria-label="Settings" onClick={() => go('Settings')}><SettingsIcon size={18} /></button>
      </header>
      <main className="page" key={`${route.section}`}><Suspense fallback={<div className="card"><Skeleton lines={4} /></div>}>
        {route.section === 'Today' && <Today key={refreshKey} crew={crew} nav={nav} onChanged={refreshCounts} />}
        {route.section === 'Chat' && <Chat crew={crew} projects={projects} initialKey={route.chatKey} onSelect={selectChat} onOpenProject={openProject} onChanged={onChanged} />}
        {route.section === 'Work' && <Work onOpenOpportunities={() => setRoute(current => ({ ...current, section: 'Opportunities', projectId: null }))} tab={route.workTab} setTab={tab => setRoute(current => ({ ...current, workTab: tab, projectId: null }))}
          projects={projects} projectId={route.projectId} setProjectId={id => setRoute(current => ({ ...current, projectId: id }))} onChanged={onChanged} />}
        {route.section === 'Opportunities' && <OpportunityPage projects={projects} request={api} crew={crew} shared={shared} initialTab={route.opportunityTab} onOpenQuest={openProject} />}
        {route.section === 'Inbox' && <Inbox tab={route.inboxTab} setTab={tab => setRoute(current => ({ ...current, inboxTab: tab }))} crew={crew} projects={projects} nav={nav} onChanged={refreshCounts} />}
        {route.section === 'Settings' && <Settings tab={route.settingsTab} setTab={tab => setRoute(current => ({ ...current, settingsTab: tab }))} crew={crew} onChanged={onChanged}
          onSignOut={signOut} onOpenChat={id => openChat(id)} goInbox={() => go('Inbox')} goOpportunities={() => go('Opportunities')} goCalendar={() => go('Work', 'calendar')} />}
      </Suspense></main>
    </div>
    <nav className="bottom-nav" aria-label="Sections">
      {NAV.map(({ section, label, Icon }) => <button key={section} className={route.section === section ? 'is-active' : ''} onClick={() => go(section)}>
        <Icon size={20} /><span>{label === 'Opportunities' ? 'Leads' : label}</span>{badge(section) > 0 && <span className="badge">{badge(section)}</span>}</button>)}
    </nav>
    {searching && <SearchOverlay onClose={() => setSearching(false)} onPick={pick} />}
    {helping && <Help onClose={() => setHelping(false)} />}
    {quickId > 0 && <QuickSheet nudgeId={quickId} onClose={() => setQuickId(0)} onChanged={refreshCounts} onReply={id => openChat(id)} />}
  </div>;
}
