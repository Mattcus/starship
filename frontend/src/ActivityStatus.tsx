import React, { useEffect, useState } from 'react';
import { Activity, CalendarDays, CheckCircle2, RefreshCw, Sparkles, Users, XCircle } from 'lucide-react';

type Request=<T>(path:string,init?:RequestInit)=>Promise<T>;
type ActivityData={generated_at:string;calendar:{configured:boolean;last_sync:string|null};opportunities:{enabled:number;healthy:number;errors:number;last_check:string|null};crew:{active:number;last_check:string|null;last_member:string|null;last_result:string|null};briefing:{date:string;updated_at:string}|null};
const ago=(value:string|null)=>{if(!value)return 'No check recorded';const minutes=Math.max(0,Math.round((Date.now()-new Date(value).getTime())/60000));if(minutes<1)return 'Just now';if(minutes<60)return `${minutes} min ago`;const hours=Math.floor(minutes/60);if(hours<24)return `${hours} hr ago`;return `${Math.floor(hours/24)} days ago`};

export default function ActivityStatus({request,onCalendar,onOpportunities,onInbox}:{request:Request;onCalendar:()=>void;onOpportunities:()=>void;onInbox:()=>void}){
 const [data,setData]=useState<ActivityData|null>(null);const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 async function load(){setBusy(true);try{setData(await request<ActivityData>('/activity'));setError('')}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 useEffect(()=>{void load()},[]);
 return <section className="activity-status panel"><div className="activity-heading"><div><span className="eyebrow"><Activity size={12}/> THE SHIP'S WATCH</span><h2>Recent system activity</h2></div><button className="icon-btn" onClick={load} disabled={busy} aria-label="Refresh system activity"><RefreshCw size={14} className={busy?'activity-spin':''}/></button></div>
  {error&&<p className="activity-error">Activity status is temporarily unavailable.</p>}
  {data&&<div className="activity-grid">
   <button className="activity-item" onClick={onCalendar}><span className="activity-icon orange"><CalendarDays size={14}/></span><span><b>Calendar</b><small>{!data.calendar.configured?'Connection not configured':data.calendar.last_sync?`Last sync ${ago(data.calendar.last_sync)}`:'No synced events recorded'}</small></span>{data.calendar.configured&&data.calendar.last_sync?<CheckCircle2 size={14} className="activity-ok"/>:<XCircle size={14} className="activity-warn"/>}</button>
   <button className="activity-item" onClick={onOpportunities}><span className="activity-icon violet"><Sparkles size={14}/></span><span><b>Opportunity sources</b><small>{data.opportunities.healthy}/{data.opportunities.enabled} verified · {data.opportunities.errors} with errors</small><small>Last check {ago(data.opportunities.last_check)}</small></span>{data.opportunities.errors?<XCircle size={14} className="activity-warn"/>:<CheckCircle2 size={14} className="activity-ok"/>}</button>
   <button className="activity-item" onClick={onInbox}><span className="activity-icon green"><Users size={14}/></span><span><b>Crew reviews</b><small>{data.crew.active} active · {data.crew.last_member?`${data.crew.last_member} checked ${ago(data.crew.last_check)}`:'No background review recorded yet'}</small></span>{data.crew.last_result==='unavailable'?<XCircle size={14} className="activity-warn"/>:<CheckCircle2 size={14} className="activity-ok"/>}</button>
   {data.briefing&&<div className="activity-item activity-briefing"><span className="activity-icon orange"><Activity size={14}/></span><span><b>Daily briefing</b><small>{data.briefing.date} · updated {ago(data.briefing.updated_at)}</small></span></div>}
  </div>}
  {!data&&!error&&<p className="activity-error">Checking the latest activity…</p>}
 </section>
}
