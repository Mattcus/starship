import React, { useEffect, useState } from 'react';
import { ArrowUpRight, CalendarDays, CircleHelp, Clock3, HeartPulse, Wallet } from 'lucide-react';

type Request = <T>(path:string,init?:RequestInit)=>Promise<T>;
type Step = {kind:string;title:string;detail:string;date:string|null;project_id?:number};
type Dashboard = {immediate_next:Step|null;work_suggestion:Step|null;calendar_fresh:boolean;calendar_connected:boolean;available_work_minutes_today:number|null};
type Financial = {profile:{current_monthly_income:number|null;creative_monthly_income:number|null;monthly_expenses:number|null;replacement_income_target:number|null;desired_employment_fraction:number|null};shipped_works:number;active_creative_work:number;creative_income_target_progress:number|null;shipped_titles:string[]};
const emptyFinancial:Financial={profile:{current_monthly_income:null,creative_monthly_income:null,monthly_expenses:null,replacement_income_target:null,desired_employment_fraction:null},shipped_works:0,active_creative_work:0,creative_income_target_progress:null,shipped_titles:[]};

export default function ExecutionDashboard({request,onProject,onCalendar,onOpportunities}:{request:Request;onProject:(id:number)=>void;onCalendar:()=>void;onOpportunities:()=>void}){
 const [data,setData]=useState<Dashboard|null>(null);const [error,setError]=useState('');
 useEffect(()=>{request<Dashboard>('/execution/next-steps').then(setData).catch(e=>setError((e as Error).message))},[]);
 const nearest=data?.immediate_next;const suggestion=data?.work_suggestion;
 return <section className="home-focus-grid">
  <article className="home-focus-card next-commitment-card">
   <div className="home-focus-kicker"><CalendarDays size={15}/> NEXT ON YOUR RADAR</div>
   <h2>Next event or deadline</h2>
   {nearest?<button className="focus-record" onClick={()=>nearest.project_id?onProject(nearest.project_id):nearest.kind==='opportunity_deadline'?onOpportunities():onCalendar()}><b>{nearest.title}</b><span>{nearest.detail}</span><ArrowUpRight size={16}/></button>:<p className="focus-empty">Nothing upcoming is recorded. Your next event or deadline will appear here.</p>}
   {data&&!data.calendar_fresh&&<small className="focus-caveat"><CircleHelp size={13}/>{data.calendar_connected?'Calendar sync is over 24 hours old.':'Calendar is not connected.'} Check the calendar before relying on availability.</small>}
  </article>
  <article className="home-focus-card work-suggestion-card">
   <div className="home-focus-kicker"><Clock3 size={15}/> WHEN YOU HAVE A CLEAR BLOCK</div>
   <h2>What to work on</h2>
   {suggestion?<button className="focus-record" onClick={()=>suggestion.project_id&&onProject(suggestion.project_id)}><b>{suggestion.title}</b><span>{suggestion.detail}</span><ArrowUpRight size={16}/></button>:<p className="focus-empty">No open task is ready from an active project. Add a task to a project when you want a concrete suggestion here.</p>}
   {data?.calendar_fresh&&data.available_work_minutes_today!==null&&<small className="focus-caveat"><Clock3 size={13}/>{Math.floor(data.available_work_minutes_today/60)}h {data.available_work_minutes_today%60}m of your configured work window remain today.</small>}
   {data&&!data.calendar_fresh&&<small className="focus-caveat"><CircleHelp size={13}/>This is a task suggestion, not a claim that your calendar is free.</small>}
  </article>
  {error&&<span className="form-error">Home suggestions are unavailable: {error}</span>}
 </section>;
}

export function LifeProgress({request}:{request:Request}){
 type Field=keyof Financial['profile'];
 type Draft=Record<Field,string>;
 const toDraft=(profile:Financial['profile']):Draft=>Object.fromEntries(Object.entries(profile).map(([key,value])=>[key,value==null?'':String(value)])) as Draft;
 const [financial,setFinancial]=useState(emptyFinancial);const [draft,setDraft]=useState<Draft>(toDraft(emptyFinancial.profile));const [busy,setBusy]=useState(false);const [saved,setSaved]=useState(false);const [error,setError]=useState('');
 useEffect(()=>{request<Financial>('/execution/financial').then(value=>{setFinancial(value);setDraft(toDraft(value.profile))}).catch(e=>setError((e as Error).message))},[]);
 const update=(key:Field,value:string)=>{setDraft(current=>({...current,[key]:value}));setSaved(false);setError('')};
 const amount=(key:Field,label:string)=>{const raw=draft[key].trim();if(!raw)return null;const value=Number(raw.replace(/[$,\s]/g,''));if(!Number.isFinite(value)||value<0)throw new Error(`${label} must be a non-negative number.`);return value};
 const fraction=()=>{const raw=draft.desired_employment_fraction.trim();if(!raw)return null;const percent=raw.endsWith('%');const value=Number(raw.replace(/[%\s,]/g,''));if(!Number.isFinite(value)||value<0)throw new Error('Desired employment fraction must be from 0 to 1, or a percentage such as 80%.');const normalized=percent||value>1?value/100:value;if(normalized>1)throw new Error('Desired employment fraction must be from 0 to 1, or a percentage such as 80%.');return normalized};
 async function save(e:React.FormEvent){e.preventDefault();setBusy(true);setSaved(false);setError('');try{const profile={current_monthly_income:amount('current_monthly_income','Current monthly income'),creative_monthly_income:amount('creative_monthly_income','Creative monthly income'),monthly_expenses:amount('monthly_expenses','Monthly expenses'),replacement_income_target:amount('replacement_income_target','Replacement income target'),desired_employment_fraction:fraction()};await request('/execution/financial',{method:'PATCH',body:JSON.stringify(profile)});const value=await request<Financial>('/execution/financial');setFinancial(value);setDraft(toDraft(value.profile));setSaved(true)}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <section className="panel life-progress-panel home-life-progress"><div className="panel-heading"><div><span className="eyebrow">FLEXIBLE WORK · FINISHED CREATIVE WORK</span><h2>Life progress</h2></div><HeartPulse size={17}/></div>
  <div className="life-progress-metrics"><div><small>CREATIVE WORK SHIPPED</small><b>{financial.shipped_works}</b></div><div><small>ACTIVE CREATIVE PROJECTS</small><b>{financial.active_creative_work}</b></div><div><small>CREATIVE INCOME / MONTH</small><b>{financial.profile.creative_monthly_income==null?'—':`$${Number(financial.profile.creative_monthly_income).toLocaleString()}`}</b></div></div>
  {financial.creative_income_target_progress!==null&&<div className="income-target-progress"><div><small>CREATIVE INCOME VS REPLACEMENT TARGET</small><b>{financial.creative_income_target_progress}%</b></div><span><i style={{width:`${financial.creative_income_target_progress}%`}}/></span></div>}
  <details className="life-progress-guide"><summary>How to use this</summary><p>Enter your approximate monthly take-home income, average creative income, monthly living costs, and the monthly creative income you would want before reducing or leaving employment. These are private planning numbers for your own comparison; Starship does not connect to your bank or verify them.</p><p>Employment fraction is your desired share of full-time hours: <b>0.8 means about four days in a five-day week</b>. “Creative work shipped” counts projects you mark complete; tasks do not count separately. Keep project status and income figures current every month or after a major change.</p></details>
  <form className="financial-form" onSubmit={save}><label><Wallet size={13}/> Current monthly income<input type="text" inputMode="decimal" value={draft.current_monthly_income} onChange={e=>update('current_monthly_income',e.target.value)} placeholder="e.g. 4,500"/></label><label>Creative monthly income<input type="text" inputMode="decimal" value={draft.creative_monthly_income} onChange={e=>update('creative_monthly_income',e.target.value)} placeholder="e.g. 800"/></label><label>Monthly expenses<input type="text" inputMode="decimal" value={draft.monthly_expenses} onChange={e=>update('monthly_expenses',e.target.value)} placeholder="e.g. 2,750"/></label><label>Replacement income target<input type="text" inputMode="decimal" value={draft.replacement_income_target} onChange={e=>update('replacement_income_target',e.target.value)} placeholder="e.g. 5,000"/></label><label>Desired employment fraction<input type="text" inputMode="decimal" value={draft.desired_employment_fraction} onChange={e=>update('desired_employment_fraction',e.target.value)} placeholder="0.8 or 80%"/></label><button className="primary" disabled={busy}>{busy?'Saving…':'Save my targets'}</button>{saved&&<span className="saved-note">Saved</span>}</form>
  {error&&<p className="form-error">{error}</p>}
 </section>;
}
