import React, { useEffect, useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { patch } from './lib/api';
import { Card, Notice, Progress, Tabs } from './components/ui';

type Usage = {
  configured: boolean; model: string;
  today_calls: number; today_limit: number;
  month_calls: number; month_call_limit: number;
  month_spend_usd: number; month_reserved_usd: number; month_spend_limit_usd: number;
};
type Status = { chat_model: 'claude' | 'local'; claude_available: boolean; ollama_primary_model: string; claude_usage: Usage };
type Request = <T>(path: string, init?: RequestInit) => Promise<T>;

export const modelName = (id: string) => id.startsWith('claude-')
  ? 'Claude ' + id.replace('claude-', '').replace(/-(\d+)-(\d+)$/, ' $1.$2').replace(/^\w/, c => c.toUpperCase())
  : id;

export default function ModelUsage({ request }: { request: Request }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  useEffect(() => { request<Status>('/models/status').then(setStatus).catch(e => setError((e as Error).message)); }, []);

  async function choose(chat_model: 'claude' | 'local') {
    setSaving(true);
    try { setStatus(await patch<Status>('/models/chat', { chat_model })); setError(''); }
    catch (e) { setError((e as Error).message); }
    finally { setSaving(false); }
  }

  if (error && !status) return <Card kicker="Models" title="Who answers the crew"><Notice error>Model settings are unavailable: {error}</Notice></Card>;
  if (!status) return <Card kicker="Models" title="Who answers the crew"><p className="muted">Loading…</p></Card>;
  const usage = status.claude_usage;
  const claude = modelName(usage.model);
  const local = status.ollama_primary_model;
  const spent = usage.month_spend_usd + usage.month_reserved_usd;
  const onClaude = status.chat_model === 'claude' && status.claude_available;
  return <Card kicker="Models" title="Who answers the crew">
    <div className="stack" style={{ gap: 14 }}>
      <div className="stack" style={{ gap: 8 }}>
        <span className="kicker">Crew chats</span>
        <div style={{ opacity: saving ? .6 : 1 }}>
          <Tabs value={status.chat_model} onChange={value => { if (!saving && value !== status.chat_model) void choose(value); }}
            options={[{ value: 'claude', label: claude }, { value: 'local', label: `Local · ${local}` }]} />
        </div>
        <p className="muted" style={{ fontSize: 14 }}>
          {onClaude
            ? `${claude} answers private chats and Main Chat. If the monthly cap is reached or Claude can't be reached, that message is answered by ${local} and labelled.`
            : status.chat_model === 'claude'
              ? `Claude isn't available (no API key, or this is a preview), so chats are answered by ${local}.`
              : `${local} answers chats for free on your PC. Complex questions may still get a short Claude review within the limits below.`}
        </p>
        <p className="meta">Background work (check-ins, opportunity scans, briefings and meetings) runs on {local}. The weekly review, application plans and applications use whichever model you choose here.</p>
      </div>
      {error && <Notice error>{error}</Notice>}
      <div className="stack" style={{ gap: 8 }}>
        <div className="row" style={{ justifyContent: 'space-between' }}><span className="kicker">Claude spend this month</span>
          <b>US${spent.toFixed(2)} of US${usage.month_spend_limit_usd.toFixed(2)}</b></div>
        <Progress value={usage.month_spend_limit_usd ? spent / usage.month_spend_limit_usd * 100 : 0} tone={spent > usage.month_spend_limit_usd * .8 ? 'flame' : 'gold'} />
        <p className="meta">{usage.month_calls} of {usage.month_call_limit} calls this month · {usage.today_calls} of {usage.today_limit} today · about US$0.03–0.04 per chat message</p>
      </div>
      <p className="meta row" style={{ gap: 6, flexWrap: 'nowrap', alignItems: 'flex-start' }}><ShieldCheck size={14} style={{ flex: 'none', marginTop: 2 }} />
        <span>Limits are enforced before each call. Whichever model answers, changes still only happen through approval cards.</span></p>
    </div>
  </Card>;
}
