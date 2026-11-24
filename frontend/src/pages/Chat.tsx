import React, { useCallback, useEffect, useRef, useState } from 'react';
import { History, MessagesSquare, Search, Send, X } from 'lucide-react';
import { api, ChatMessage, Conversation, Crew, Project, post, timeAgo } from '../lib/api';
import { ApprovalCard, ChatContent, useChatTasks } from '../ChatContent';
import { Avatar, Empty, Notice } from '../components/ui';
import { modelName } from '../ModelUsage';

type Page = { messages: ChatMessage[]; has_more: boolean };
type Hit = { conversation: string; conversation_title: string; id: number; speaker: string; content: string; created_at: string };

const KIND_LABEL: Record<string, string> = { check_in: 'check-in', follow_up: 'follow-up', handoff: 'handoff', idea: 'idea', huddle: 'huddle' };
const STEERABLE = new Set(['check_in', 'follow_up', 'idea', 'huddle']);

/** Which model wrote a crew message, e.g. "Claude Sonnet 5.5" or "Local · qwen3.5:9b · Claude limit reached". */
function modelTag(message: ChatMessage): string {
  const name = (message.model_name || '').trim();
  if (name.startsWith('claude-')) return modelName(name);
  const review = name.match(/^(.+?) \+ (claude-[\w-]+)/);
  if (review) return `Local · ${review[1]} + ${modelName(review[2])} review`;
  if (message.provider === 'ollama' || /^(qwen|llama|gemma|mistral|phi|deepseek)/i.test(name)) return `Local · ${name}`;
  return '';
}

function endpoint(key: string) {
  return key === 'main' ? '/team-chat' : `/chat/members/${key.replace('member-', '')}`;
}

export default function Chat({ crew, projects, initialKey, onSelect, onOpenProject, onChanged }: {
  crew: Crew[]; projects: Project[]; initialKey: string; onSelect: (key: string) => void; onOpenProject: (id: number) => void; onChanged: () => void;
}) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [active, setActiveState] = useState(initialKey);
  const setActive = useCallback((key: string) => { setActiveState(key); onSelect(key); }, [onSelect]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [answering, setAnswering] = useState('');
  const [lessened, setLessened] = useState<number[]>([]);
  const scroller = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const tasks = useChatTasks(projects, api);

  useEffect(() => { setActiveState(initialKey); }, [initialKey]);
  useEffect(() => {
    api<{ chat_model: string; claude_available: boolean; ollama_primary_model: string; claude_usage: { model: string } }>('/models/status')
      .then(status => setAnswering(status.chat_model === 'claude' && status.claude_available ? modelName(status.claude_usage.model) : `Local · ${status.ollama_primary_model}`))
      .catch(() => setAnswering(''));
  }, []);

  const loadTabs = useCallback(async () => {
    try { setConversations(await api<Conversation[]>('/conversations')); } catch (e) { setError((e as Error).message); }
  }, []);

  const loadLatest = useCallback(async (key: string, keepScroll = false) => {
    try {
      const page = await api<Page>(endpoint(key));
      setMessages(page.messages); setHasMore(page.has_more); setError('');
      if (!keepScroll) stickToBottom.current = true;
    } catch (e) { setError((e as Error).message); }
  }, []);

  useEffect(() => { setMessages([]); setHasMore(false); void loadLatest(active).then(loadTabs); }, [active, loadLatest, loadTabs]);

  // Crew members message on their own schedule; keep the open thread fresh.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible' && !sending) { void loadLatest(active, true); void loadTabs(); }
    }, 20000);
    return () => window.clearInterval(timer);
  }, [active, sending, loadLatest, loadTabs]);

  useEffect(() => {
    const element = scroller.current;
    if (element && stickToBottom.current) element.scrollTop = element.scrollHeight;
  }, [messages, sending]);

  async function loadEarlier() {
    if (!messages.length) return;
    const element = scroller.current;
    const before = element ? element.scrollHeight - element.scrollTop : 0;
    try {
      const page = await api<Page>(`${endpoint(active)}?before_id=${messages[0].id}`);
      stickToBottom.current = false;
      setMessages([...page.messages, ...messages]); setHasMore(page.has_more);
      requestAnimationFrame(() => { if (element) element.scrollTop = element.scrollHeight - before; });
    } catch (e) { setError((e as Error).message); }
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || sending) return;
    setSending(true); setError(''); setDraft('');
    stickToBottom.current = true;
    setMessages(current => [...current, { id: -Date.now(), role: 'user', content, provider: '', model_name: '', approval_action: '', approval_status: '', kind: 'chat', created_at: new Date().toISOString(), speaker: 'You' }]);
    try {
      const page = await post<Page>(endpoint(active), active === 'main' ? { content, mode: 'roundtable' } : { content });
      setMessages(page.messages); setHasMore(page.has_more); onChanged(); void loadTabs();
    } catch (e) { setError((e as Error).message); setDraft(content); void loadLatest(active); }
    finally { setSending(false); }
  }

  async function resolve(message: ChatMessage, approved: boolean, selected?: string[]) {
    setBusy(true); setError('');
    try {
      const url = active === 'main' ? `/team-chat/approvals/${message.id}` : `/chat/approvals/${message.id}`;
      await post(url, { approved, selected });
      let action: { tool?: string } = {};
      try { action = JSON.parse(message.approval_action || '{}'); } catch { /* not JSON */ }
      onChanged();
      if (approved && action.tool === 'bring_in_crew') {
        setActive('main');
        // Invited teammates reply in the background; refresh as they arrive.
        [4000, 10000, 20000, 40000].forEach(delay => window.setTimeout(() => void loadLatest('main', true), delay));
      } else await loadLatest(active, true);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function lessOfThis(message: ChatMessage) {
    setLessened(current => [...current, message.id]);
    try { await post('/check-ins/less', { message_id: message.id, main_chat: active === 'main' }); }
    catch (e) { setLessened(current => current.filter(id => id !== message.id)); setError((e as Error).message); }
  }

  async function runSearch(event: React.FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2) { setHits(null); return; }
    try { setHits(await api<Hit[]>(`/chat/search?q=${encodeURIComponent(query.trim())}`)); } catch (e) { setError((e as Error).message); }
  }

  const current = conversations.find(item => item.key === active);
  const member = current?.member || null;
  const title = active === 'main' ? 'Main Chat' : member?.name || 'Chat';
  const subtitle = active === 'main' ? 'The whole crew. Whoever is best placed answers.' : member?.role || '';

  return <div className="chat-layout">
    <aside className="chat-tabs" aria-label="Conversations">
      <form onSubmit={runSearch} className="row" style={{ gap: 6, flexWrap: 'nowrap', marginBottom: 6 }}>
        <input value={query} onChange={event => { setQuery(event.target.value); if (!event.target.value) setHits(null); }} placeholder="Search all chats" aria-label="Search chat history" />
        <button className="icon-button" aria-label="Search"><Search size={16} /></button>
      </form>
      <div className="chat-tab-row">{conversations.map(item => <button key={item.key} className={'chat-tab' + (item.key === active ? ' is-active' : '')} onClick={() => { setHits(null); setActive(item.key); }}>
        {item.key === 'main' ? <span className="avatar tint-flame"><MessagesSquare size={16} /></span> : <Avatar name={item.title} crew={crew} />}
        <span className="grow"><b>{item.title}</b><small>{item.last_message || (item.key === 'main' ? 'Everyone together' : item.member?.role)}</small></span>
        {item.unread > 0 && item.key !== active && <span className="badge">{item.unread}</span>}
      </button>)}</div>
    </aside>

    <section className="card chat-panel2">
      <div className="chat-top">
        {active === 'main' ? <span className="avatar tint-flame"><MessagesSquare size={16} /></span> : <Avatar name={title} crew={crew} />}
        <div style={{ flex: 1 }}><b>{title}</b><small>{subtitle}</small></div>
        {hits && <button className="btn btn-quiet btn-sm" onClick={() => setHits(null)}><X size={14} /> Close search</button>}
      </div>
      {error && <div style={{ padding: '10px 18px 0' }}><Notice error>{error}</Notice></div>}
      {hits ? <div className="chat-scroll">
        <span className="kicker">{hits.length} result{hits.length === 1 ? '' : 's'} for “{query}”</span>
        {hits.length ? hits.map(hit => <button key={`${hit.conversation}-${hit.id}`} className="list-row" onClick={() => { setHits(null); setActive(hit.conversation); }}>
          <span className="grow"><b>{hit.conversation_title}</b> <span className="meta">· {hit.speaker} · {timeAgo(hit.created_at)}</span><span className="sub">{hit.content}</span></span>
        </button>) : <Empty title="Nothing found">Every message is kept, so try a different word.</Empty>}
      </div> : <div className="chat-scroll" ref={scroller} onScroll={event => {
        const element = event.currentTarget; stickToBottom.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
      }}>
        {hasMore && <button className="btn btn-quiet btn-sm load-earlier" onClick={loadEarlier}><History size={14} /> Load earlier messages</button>}
        {!messages.length && !sending && <Empty title={active === 'main' ? 'Talk to the whole crew' : `Talk it through with ${title}`}>
          {active === 'main' ? 'Ask anything; the right person will answer and others will add a view when it helps.' : `${title} can also move a conversation to Main Chat when a teammate is needed.`}</Empty>}
        {messages.map(message => {
          const mine = message.role === 'user';
          const speaker = mine ? 'You' : (message.speaker && message.speaker !== 'The Crew' ? message.speaker : active === 'main' ? 'Crew' : title);
          let action: unknown = null;
          try { action = message.approval_action ? JSON.parse(message.approval_action) : null; } catch { action = null; }
          const crewInitiated = !mine && !!KIND_LABEL[message.kind];
          return <div key={message.id} className={'msg' + (mine ? ' mine' : '') + (crewInitiated ? ' crew-initiated' : '')}>
            <div className="who">{!mine && <Avatar name={speaker} crew={crew} small />}<span>{speaker}</span>
              {crewInitiated && <span className="chip gold">{KIND_LABEL[message.kind]}</span>}
              <span>{timeAgo(message.created_at)}</span>
              {!mine && modelTag(message) && <span className={'model-tag' + (/limit|unavailable|too long/.test(modelTag(message)) ? ' fallback' : '')}>{modelTag(message)}</span>}</div>
            <div className="bubble">
              <ChatContent text={message.content} projects={projects} tasks={tasks} onOpenProject={onOpenProject} />
              {action ? <ApprovalCard action={action} status={message.approval_status} busy={busy} projects={projects} tasks={tasks}
                onResolve={(approved, selected) => void resolve(message, approved, selected)} onOpenProject={onOpenProject} /> : null}
            </div>
            {!mine && STEERABLE.has(message.kind) && <button className="less-of-this" disabled={lessened.includes(message.id)} onClick={() => void lessOfThis(message)}>
              {lessened.includes(message.id) ? 'Got it, less of that' : 'Less of this'}</button>}
          </div>;
        })}
        {sending && <div className="thinking"><i /><i /><i /><span>{active === 'main' ? 'The crew is' : `${title} is`} thinking{answering ? ` · ${answering}` : ''}</span></div>}
      </div>}
      <form className="composer" onSubmit={send}>
        <textarea rows={1} value={draft} disabled={!!hits} placeholder={active === 'main' ? 'Message the crew' : `Message ${title}`}
          onChange={event => setDraft(event.target.value)}
          onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !('ontouchstart' in window)) { event.preventDefault(); void send(event); } }} />
        <button className="btn btn-primary" disabled={!draft.trim() || sending || !!hits} aria-label="Send"><Send size={16} /></button>
      </form>
    </section>
  </div>;
}
