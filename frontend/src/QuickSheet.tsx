import React, { useEffect, useState } from 'react';
import { Check, Clock3 } from 'lucide-react';
import { api, post } from './lib/api';
import { Modal, Notice, Skeleton } from './components/ui';

type Options = {
  id: number; title: string; message: string; kind: string; status: string; crew_member_id: number | null;
  actions: { id: string; label: string }[]; commitments: { id: number; title: string; for_date: string }[];
};

/** Answer a reminder in one tap. Opened by tapping a notification on iPhone, where notifications can't carry buttons. */
export default function QuickSheet({ nudgeId, onClose, onChanged, onReply }: { nudgeId: number; onClose: () => void; onChanged: () => void; onReply: (memberId: number) => void }) {
  const [options, setOptions] = useState<Options | null>(null);
  const [answered, setAnswered] = useState<string[]>([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { api<Options>(`/nudges/${nudgeId}/quick`).then(setOptions).catch(e => setError((e as Error).message)); }, [nudgeId]);

  async function respond(action: string, closes: boolean, commitmentId?: number) {
    setBusy(true); setError('');
    try {
      const result = await post<{ message: string; options: Options }>(`/nudges/${nudgeId}/quick`, { action });
      setMessage(result.message); setOptions(result.options); onChanged();
      if (commitmentId) setAnswered(current => [...current, String(commitmentId)]);
      if (closes) window.setTimeout(onClose, 900);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  const left = (options?.commitments || []).filter(item => !answered.includes(String(item.id)));
  return <Modal kicker="Quick response" title={options?.title || 'Loading…'} onClose={onClose}>
    {error && <Notice error>{error}</Notice>}
    {message && <Notice>{message}</Notice>}
    {!options && !error && <Skeleton lines={3} />}
    {options && <div className="stack quick-sheet" style={{ gap: 12 }}>
      <p>{options.message.length > 500 ? `${options.message.slice(0, 500)}…` : options.message}</p>
      {left.map(item => <div className="quick-commitment" key={item.id}><b>{item.title}</b><div className="row" style={{ gap: 6 }}>
        <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => respond(`commitment_${item.id}_done`, left.length === 1, item.id)}><Check size={14} /> Done</button>
        <button className="btn btn-sm" disabled={busy} onClick={() => respond(`commitment_${item.id}_tomorrow`, left.length === 1, item.id)}>Tomorrow</button>
        <button className="btn btn-quiet btn-sm" disabled={busy} onClick={() => respond(`commitment_${item.id}_dropped`, left.length === 1, item.id)}>Let go</button></div></div>)}
      <div className="quick-actions">
        {options.actions.filter(item => !item.id.startsWith('commitment_')).map((item, index) => <button key={item.id} className={'btn' + (index === 0 && !['snooze', 'dismiss'].includes(item.id) ? ' btn-primary' : '')} disabled={busy} onClick={() => respond(item.id, true)}>
          {item.id === 'snooze' && <Clock3 size={15} />}{item.label}</button>)}
        {options.crew_member_id && <button className="btn" onClick={() => { onClose(); onReply(options.crew_member_id!); }}>Reply in chat</button>}
      </div>
    </div>}
  </Modal>;
}
