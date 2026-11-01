import React, { useEffect, useState } from 'react';
import { BrainCircuit, ShieldCheck } from 'lucide-react';

type Status = {
  configured:boolean; enabled:boolean; model:string;
  today_calls:number; today_limit:number;
  month_calls:number; month_call_limit:number;
  month_spend_usd:number; month_reserved_usd:number; month_spend_limit_usd:number;
};
type Request = <T>(path:string,init?:RequestInit)=>Promise<T>;

export default function ModelUsage({request}:{request:Request}){
  const [status,setStatus]=useState<Status|null>(null);
  const [error,setError]=useState('');
  useEffect(()=>{request<{claude_usage:Status}>('/models/status').then(result=>setStatus(result.claude_usage)).catch(e=>setError((e as Error).message))},[]);
  const spent=(status?.month_spend_usd||0)+(status?.month_reserved_usd||0);
  return <section className="panel model-usage-panel">
    <div className="panel-heading"><div><span className="eyebrow">OPTIONAL DEEP REVIEW</span><h2>Claude usage</h2></div><BrainCircuit size={18}/></div>
    {error?<p className="muted">Usage information is unavailable: {error}</p>:!status?<p className="muted">Loading usage…</p>:<>
      <p className="muted">Local Qwen handles normal conversations. {status.configured&&status.enabled?`${status.model} is available to the crew for complex reviews within these limits.`:'Claude deep review is not currently configured; conversations stay local.'}</p>
      <div className="claude-usage-metrics"><div><small>THIS MONTH</small><b>{status.month_calls} / {status.month_call_limit} calls</b></div><div><small>SPEND + RESERVED</small><b>US${spent.toFixed(2)} / US${status.month_spend_limit_usd.toFixed(2)}</b></div><div><small>TODAY</small><b>{status.today_calls} / {status.today_limit} calls</b></div></div>
      {status.configured&&status.enabled&&status.month_calls===0&&<p className="claude-usage-empty">No Claude reviews have been recorded this month. Everyday chat stays on local Qwen; Claude is considered only for deeper project, opportunity-fit, conflict, or unusually complex reasoning.</p>}
      <div className="model-usage-note"><ShieldCheck size={15}/><span>Daily, monthly, per-call token, and spend limits are enforced automatically. Claude cannot make project or calendar changes; those still require the usual approval card.</span></div>
    </>}
  </section>;
}
