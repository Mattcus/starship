import React, { useEffect, useState } from 'react';
import { ArrowUpRight, CalendarClock, Check, Clock3, Crosshair, ExternalLink, MapPin, PauseCircle, Wallet, X } from 'lucide-react';
import { Crew, Request, shortDate } from './lib/api';

type QuestChoice = { id: number; title: string; status?: string };
import { Avatar, Empty, Notice, Skeleton } from './components/ui';
import ApplicationPack from './ApplicationPack';

type DateRow = { label: string; date: string; until?: string | null; days: number };
type TimeCheck = { verdict: string; needed: number | null; free: number | null } | null;
export type OpportunityCard = {
  id: number; title: string; organisation: string; type: string; stage: string; recommended_by: string; fit: number | null; priority: number | null;
  what: string; why: string; dates: DateRow[]; where: string; money: string; time: TimeCheck; source_url: string; has_pack: boolean; project_id: number | null; task_id: number | null;
};
type Brief = OpportunityCard & {
  description: string; why_full: string; next_action: string; eligibility: string; expenses: string; effort_hours: number | null; how_to_apply: string; summary: string;
  requirements: string[]; to_do: { title: string; status: string; note: string }[]; to_do_is_guess: boolean; notes: string;
  quest: { id: number; title: string } | null; mission: { id: number; title: string; status: string } | null; is_event: boolean; application_pack: string; pipeline_stage: string;
};

const TIME_LABEL: Record<string, string> = { fits: 'You have time', tight: 'Tight on time', no: 'Not enough time', unknown: 'Time needed unknown', open: 'No closing date' };
const when = (row: DateRow) => `${row.label} ${shortDate(row.date)}${row.until ? `–${shortDate(row.until)}` : ''}${row.days >= 0 && row.days <= 14 ? ` · ${row.days === 0 ? 'today' : row.days === 1 ? 'tomorrow' : `in ${row.days} days`}` : ''}`;

function Score({ label, value }: { label: string; value: number | null }) {
  if (value == null) return null;
  return <span className="score-dial" style={{ '--score': value } as React.CSSProperties} aria-label={`${label} ${value} out of 100`}><b>{value}</b><span>{label}</span></span>;
}

function TimeLine({ time }: { time: TimeCheck }) {
  if (!time || time.verdict === 'open') return null;
  return <span className={`time-line is-${time.verdict}`}><Clock3 size={13} />{TIME_LABEL[time.verdict] || ''}{time.needed ? ` · about ${time.needed}h needed` : ''}{time.free != null ? `, ${time.free}h free` : ''}</span>;
}

function Card({ card, crew, children, onOpen, leaving }: { card: OpportunityCard; crew: Crew[]; children?: React.ReactNode; onOpen: () => void; leaving?: string }) {
  return <article className={'opp-card' + (leaving ? ` is-leaving-${leaving}` : '')}>
    <header className="opp-card-head">
      {card.recommended_by ? <span className="opp-from"><Avatar name={card.recommended_by} crew={crew} small /><span><b>{card.recommended_by}</b> recommends</span></span> : <span className="opp-from meta">Added by you</span>}
      <span className="chip">{card.type}</span>
    </header>
    <button className="opp-card-title" onClick={onOpen}><h3>{card.title}</h3>{card.organisation && <span className="meta">{card.organisation}</span>}</button>
    <div className="opp-scores"><Score label="Fit" value={card.fit} /><Score label="Priority" value={card.priority} />
      <div className="opp-dates">{card.dates.map(row => <span key={row.label} className={'opp-date' + (row.label === 'Closes' && row.days <= 7 ? ' is-soon' : '')}><CalendarClock size={13} />{when(row)}</span>)}
        {card.where && <span className="opp-date"><MapPin size={13} />{card.where}</span>}{card.money && <span className="opp-date"><Wallet size={13} />{card.money}</span>}</div></div>
    {card.what && <p className="opp-what">{card.what}</p>}
    {card.why && <p className="opp-why"><span className="kicker">Why you</span>{card.why}</p>}
    <TimeLine time={card.time} />
    {children}
  </article>;
}

/** New opportunities, one big card at a time: interested, not interested, or not right now. */
export function OpportunityDeck({ request, crew, quests, onChanged, onOpenQuest }: { request: Request; crew: Crew[]; quests: QuestChoice[]; onChanged: () => void; onOpenQuest?: (id: number) => void }) {
  const [cards, setCards] = useState<OpportunityCard[] | null>(null);
  const [leaving, setLeaving] = useState<Record<number, string>>({});
  const [later, setLater] = useState<OpportunityCard | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [decided, setDecided] = useState(0);
  const load = () => request<OpportunityCard[]>('/opportunities/deck').then(setCards).catch(e => setError((e as Error).message));
  useEffect(() => { void load(); }, []);

  async function decide(card: OpportunityCard, decision: string, revisit_on?: string) {
    setError('');
    try {
      await request(`/opportunities/${card.id}/decide`, { method: 'POST', body: JSON.stringify({ decision, revisit_on: revisit_on || null }) });
      // The card flies off in the direction of the choice, then the rest close up.
      setLeaving(current => ({ ...current, [card.id]: decision === 'interested' ? 'right' : decision === 'not_interested' ? 'left' : 'down' }));
      window.setTimeout(() => { setCards(current => current?.filter(row => row.id !== card.id) || null); setDecided(count => count + 1); }, 320);
      onChanged();
    } catch (e) { setError((e as Error).message); }
  }

  if (!cards) return error ? <Notice error>{error}</Notice> : <div className="card"><Skeleton lines={5} /></div>;
  return <section className="opp-deck-wrap">
    {error && <Notice error>{error}</Notice>}
    <div className="opp-deck-head"><span className="kicker">{cards.length ? `${cards.length} to decide` : 'All decided'}</span>{decided > 0 && <span className="meta">{decided} decided just now</span>}</div>
    {cards.length ? <div className="opp-deck">{cards.map(card => <Card key={card.id} card={card} crew={crew} leaving={leaving[card.id]} onOpen={() => setOpen(card.id)}>
      <div className="opp-choices">
        <button className="btn opp-no" onClick={() => decide(card, 'not_interested')}><X size={16} /> Not interested</button>
        <button className="btn opp-later" onClick={() => setLater(card)}><PauseCircle size={16} /> Not right now</button>
        <button className="btn btn-primary opp-yes" onClick={() => decide(card, 'interested')}><Check size={16} /> Interested</button>
      </div>
      <button className="btn btn-quiet btn-sm opp-more" onClick={() => setOpen(card.id)}>Full brief <ArrowUpRight size={13} /></button>
    </Card>)}</div>
      : <Empty title="Nothing new to decide">The crew adds cards here as they find opportunities. Your Interested ones are in the next tab.</Empty>}
    {later && <LaterSheet card={later} onClose={() => setLater(null)} onConfirm={date => { const card = later; setLater(null); void decide(card, 'not_now', date); }} />}
    {open && <OpportunityBrief id={open} request={request} crew={crew} quests={quests} onClose={() => setOpen(null)} onChanged={() => { void load(); onChanged(); }} onOpenQuest={onOpenQuest} />}
  </section>;
}

function LaterSheet({ card, onClose, onConfirm }: { card: OpportunityCard; onClose: () => void; onConfirm: (date: string) => void }) {
  const [date, setDate] = useState('');
  return <div className="scrim" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="modal brief-small" role="dialog" aria-label="Not right now">
      <h2>Not right now</h2>
      <p className="muted">“{card.title}” is set aside without counting against similar opportunities. Starship brings it back on the date you choose, or when a new round opens.</p>
      <label>Bring it back on (optional)<input type="date" value={date} onChange={event => setDate(event.target.value)} /></label>
      <div className="modal-actions"><button className="btn btn-quiet" onClick={onClose}>Cancel</button><button className="btn btn-primary" onClick={() => onConfirm(date)}>Set aside</button></div>
    </div>
  </div>;
}

/** The ones you said yes to, ready to build an application or activate as a mission. */
export function InterestedCards({ request, crew, quests, onChanged, onOpenQuest }: { request: Request; crew: Crew[]; quests: QuestChoice[]; onChanged: () => void; onOpenQuest?: (id: number) => void }) {
  const [cards, setCards] = useState<OpportunityCard[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState('');
  const load = () => request<OpportunityCard[]>('/opportunities/interested').then(setCards).catch(e => setError((e as Error).message));
  useEffect(() => { void load(); }, []);
  if (!cards) return error ? <Notice error>{error}</Notice> : <div className="card"><Skeleton lines={5} /></div>;
  return <section>
    {cards.length ? <div className="opp-grid">{cards.map(card => <Card key={card.id} card={card} crew={crew} onOpen={() => setOpen(card.id)}>
      <div className="opp-choices"><button className="btn btn-primary" onClick={() => setOpen(card.id)}><Crosshair size={15} /> Open brief</button>
        {card.has_pack && <span className="chip teal">Application started</span>}</div>
    </Card>)}</div> : <Empty title="Nothing here yet">Opportunities you mark Interested wait here until you build an application or activate them.</Empty>}
    {open && <OpportunityBrief id={open} request={request} crew={crew} quests={quests} onClose={() => setOpen(null)} onChanged={() => { void load(); onChanged(); }} onOpenQuest={onOpenQuest} />}
  </section>;
}

/** Everything about one opportunity, from the Opportunities page or from its mission. */
export function OpportunityBrief({ id, request, crew, quests, onClose, onChanged, onOpenQuest }: {
  id: number; request: Request; crew: Crew[]; quests: QuestChoice[]; onClose: () => void; onChanged: () => void; onOpenQuest?: (id: number) => void;
}) {
  const [brief, setBrief] = useState<Brief | null>(null);
  const [activating, setActivating] = useState(false);
  const [questId, setQuestId] = useState('');
  const [showPack, setShowPack] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const load = () => request<Brief>(`/opportunities/${id}/brief`).then(setBrief).catch(e => setError((e as Error).message));
  useEffect(() => { void load(); }, [id]);
  useEffect(() => { const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); }; window.addEventListener('keydown', onKey); return () => window.removeEventListener('keydown', onKey); }, [onClose]);

  async function call(path: string, body: unknown, message: string) {
    setError(''); setNotice('');
    try { const result = await request<{ quest_id?: number }>(path, { method: path.endsWith('/decide') || path.endsWith('/activate') ? 'POST' : 'PATCH', body: JSON.stringify(body) }); setNotice(message); await load(); onChanged(); return result; }
    catch (e) { setError((e as Error).message); return null; }
  }
  const open = quests.filter(quest => !['done', 'archived'].includes(quest.status || ''));

  return <div className="scrim brief-scrim" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="brief-sheet" role="dialog" aria-label="Opportunity brief">
      <button className="icon-button brief-close" aria-label="Close" onClick={onClose}><X size={18} /></button>
      {!brief ? (error ? <Notice error>{error}</Notice> : <Skeleton lines={8} />) : <>
        <header className="brief-head">
          <span className="kicker">{brief.type}{brief.organisation ? ` · ${brief.organisation}` : ''}</span>
          <h2>{brief.title}</h2>
          {brief.recommended_by && <span className="opp-from"><Avatar name={brief.recommended_by} crew={crew} small /><span><b>{brief.recommended_by}</b> recommends this</span></span>}
          <div className="opp-scores"><Score label="Fit" value={brief.fit} /><Score label="Priority" value={brief.priority} /><TimeLine time={brief.time} /></div>
        </header>
        {notice && <Notice>{notice}</Notice>}{error && <Notice error>{error}</Notice>}

        <div className="brief-actions">
          {brief.pipeline_stage === 'new' && <>
            <button className="btn btn-primary" onClick={() => call(`/opportunities/${id}/decide`, { decision: 'interested' }, 'Marked interested.')}><Check size={15} /> Interested</button>
            <button className="btn" onClick={() => call(`/opportunities/${id}/decide`, { decision: 'not_interested' }, 'Marked not interested.')}><X size={15} /> Not interested</button></>}
          {!brief.mission && !['closed', 'declined', 'archived'].includes(brief.pipeline_stage) && <button className="btn btn-primary" onClick={() => setActivating(!activating)}><Crosshair size={15} /> Activate</button>}
          {brief.mission && brief.quest && <button className="btn" onClick={() => { onClose(); onOpenQuest?.(brief.quest!.id); }} disabled={!onOpenQuest}>Mission: {brief.mission.title} · {brief.quest.title}</button>}
          {!brief.is_event && <button className="btn" onClick={() => setShowPack(!showPack)}>{brief.has_pack ? 'Application' : 'Build my application'}</button>}
          {!['closed', 'declined', 'archived'].includes(brief.pipeline_stage) && <button className="btn btn-quiet" onClick={() => call(`/opportunities/${id}/decide`, { decision: 'not_now' }, 'Set aside for now.')}><PauseCircle size={15} /> Not right now</button>}
          {brief.source_url && <a className="btn btn-quiet" href={brief.source_url} target="_blank" rel="noreferrer"><ExternalLink size={15} /> Source</a>}
        </div>

        {activating && <div className="brief-activate">
          <b>Make this a mission</b>
          <p className="muted">Starship adds “{brief.is_event ? 'Attend' : 'Apply'}: {brief.title}”{brief.is_event ? ' on its date' : ' due the day before it closes'}, with its steps as a checklist.</p>
          <label>Put it in<select value={questId} onChange={event => setQuestId(event.target.value)}>
            <option value="">A new side quest of its own</option>{open.map(quest => <option key={quest.id} value={quest.id}>{quest.title}</option>)}</select></label>
          <div className="row"><button className="btn btn-primary" onClick={async () => { const made = await call(`/opportunities/${id}/activate`, { quest_id: questId ? Number(questId) : null }, 'Activated. The mission is in your quest log.'); if (made) setActivating(false); }}><Crosshair size={15} /> Activate</button>
            <button className="btn btn-quiet" onClick={() => setActivating(false)}>Cancel</button></div>
        </div>}

        {showPack && <div className="brief-section"><ApplicationPack opportunity={{ id: brief.id, application_pack: brief.application_pack, pipeline_stage: brief.pipeline_stage }} request={request}
          onChange={() => { void load(); }} onApplied={() => void call(`/opportunities/${id}`, { pipeline_stage: 'applied' }, 'Marked as applied. The crew will follow up.')} /></div>}

        <div className="brief-grid">
          <div className="brief-section span-2"><span className="kicker">What it is</span><p>{brief.summary || brief.description || 'No description yet.'}</p></div>
          {(brief.why_full || brief.next_action) && <div className="brief-section span-2"><span className="kicker">Why you should</span><p>{brief.why_full}</p>{brief.next_action && <p className="meta">Next: {brief.next_action}</p>}</div>}
          <div className="brief-section"><span className="kicker">Dates</span>{brief.dates.length ? brief.dates.map(row => <p key={row.label} className={row.label === 'Closes' && row.days <= 7 ? 'is-soon' : ''}>{when(row)}</p>) : <p className="muted">No dates recorded.</p>}</div>
          <div className="brief-section"><span className="kicker">Where and money</span><p>{brief.where || 'Location not recorded'}</p>{brief.money && <p>{brief.money}</p>}{brief.expenses && <p className="meta">Costs: {brief.expenses}</p>}</div>
          <div className="brief-section"><span className="kicker">Requirements</span>{brief.requirements.length ? <ul>{brief.requirements.map(row => <li key={row}>{row}</li>)}</ul>
            : <p className="muted">{brief.has_pack ? 'None listed.' : 'Build the application to have the crew read what it asks for.'}</p>}
            {brief.eligibility && brief.eligibility !== 'unknown' && <p className="meta">Eligibility: {brief.eligibility}</p>}{brief.how_to_apply && <p className="meta">How to apply: {brief.how_to_apply}</p>}</div>
          <div className="brief-section"><span className="kicker">To prepare{brief.to_do_is_guess ? ' (usual steps)' : ''}</span><ul className="brief-todo">{brief.to_do.map(row => <li key={row.title}><span className={`dot is-${row.status}`} />{row.title}{row.note && <span className="meta"> · {row.note}</span>}</li>)}</ul></div>
          {brief.notes && <div className="brief-section span-2"><span className="kicker">Notes</span><p>{brief.notes}</p></div>}
        </div>
      </>}
    </section>
  </div>;
}
