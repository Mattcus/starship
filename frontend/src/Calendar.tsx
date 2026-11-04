import React, { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, ArrowRight, CalendarDays, Check, RefreshCw, X } from 'lucide-react';

type Project={id:number;title:string};
type Event={id:number;title:string;description:string;calendar_name:string;calendar_color:string;start_at:string;end_at:string;all_day:boolean};
type Block={id:number;title:string;start_at:string;end_at:string;project_id:number|null;task_id:number|null;reason:string;status:string;created_by:string};
type Task={id:number;title:string;status:string};
type Status={configured:boolean;calendar_name:string;read_calendar_names:string;write_calendar_name:string;timezone:string;working_hours:{start:string;end:string;days:number[]};last_synced_at:string|null};
type Request=<T>(path:string,init?:RequestInit)=>Promise<T>;
type TimedItem={id:string;title:string;calendar_name:string;color:string;start:string;end:string;pending?:boolean;event?:Event};
type Rule={id:number;title:string;title_key:string;important:boolean;project_id:number|null};
const ruleKey=(title:string)=>(title.toLowerCase().match(/[\p{L}\p{N}_]+/gu)||[]).join(' ');
type PlacedItem=TimedItem&{top:number;height:number;left:number;width:number};

function mondayOf(date:Date){const value=new Date(date);value.setHours(0,0,0,0);value.setDate(value.getDate()-((value.getDay()+6)%7));return value}
function localDateTime(value:Date){const local=new Date(value.getTime()-value.getTimezoneOffset()*60000);return local.toISOString().slice(0,16)}
function atTime(date:Date,time:string){const [hour,minute]=time.split(':').map(Number);const value=new Date(date);value.setHours(hour||0,minute||0,0,0);return value}
function fmtTime(value:string,allDay=false){return allDay?'All day':new Date(value).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})}
function minuteOfDay(value:string){const [hour,minute]=value.split(':').map(Number);return (hour||0)*60+(minute||0)}
function placeOverlaps(items:TimedItem[],day:Date,windowStart:number,windowEnd:number,pixelsPerHour:number):PlacedItem[]{
  const dayStart=new Date(day);dayStart.setHours(0,0,0,0);const dayEnd=new Date(dayStart);dayEnd.setDate(dayEnd.getDate()+1);
  const visibleStart=dayStart.getTime()+windowStart*60000;const visibleEnd=dayStart.getTime()+windowEnd*60000;const pxPerMinute=pixelsPerHour/60;
  const sorted=items.map(item=>{const start=Math.max(new Date(item.start).getTime(),dayStart.getTime(),visibleStart);const end=Math.min(new Date(item.end).getTime(),dayEnd.getTime(),visibleEnd);return {...item,startMs:start,endMs:end,top:(start-visibleStart)/60000*pxPerMinute,height:Math.max(22,(end-start)/60000*pxPerMinute)}}).filter(item=>item.endMs>item.startMs).sort((a,b)=>a.startMs-b.startMs||a.endMs-b.endMs);
  const placed:PlacedItem[]=[];let cluster:typeof sorted=[];let clusterEnd=0;
  const flush=()=>{if(!cluster.length)return;const laneEnds:number[]=[];const assignments=cluster.map(item=>{let lane=laneEnds.findIndex(end=>end<=item.startMs);if(lane<0)lane=laneEnds.length;laneEnds[lane]=item.endMs;return {item,lane}});const count=laneEnds.length;for(const {item,lane} of assignments)placed.push({...item,left:lane/count*100,width:100/count,top:item.top,height:item.height});cluster=[]};
  for(const item of sorted){if(cluster.length&&item.startMs>=clusterEnd)flush();cluster.push(item);clusterEnd=Math.max(clusterEnd,item.endMs)}flush();return placed;
}

export default function Calendar({projects,request}:{projects:Project[];request:Request}){
  const [week,setWeek]=useState(()=>mondayOf(new Date()));
  const [events,setEvents]=useState<Event[]>([]);const [blocks,setBlocks]=useState<Block[]>([]);const [status,setStatus]=useState<Status|null>(null);
  const [projectId,setProjectId]=useState('');const [taskId,setTaskId]=useState('');const [tasks,setTasks]=useState<Task[]>([]);
  const [title,setTitle]=useState('');const [reason,setReason]=useState('');const [startAt,setStartAt]=useState('');const [endAt,setEndAt]=useState('');
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [notice,setNotice]=useState('');
  const [selected,setSelected]=useState<Event|null>(null);const [rules,setRules]=useState<Rule[]>([]);
  const days=useMemo(()=>Array.from({length:7},(_,i)=>{const d=new Date(week);d.setDate(d.getDate()+i);return d}),[week]);
  const weekWindow=useMemo(()=>{
    const starts:number[]=[];const ends:number[]=[];
    const weekStart=new Date(week);const weekEnd=new Date(week);weekEnd.setDate(weekEnd.getDate()+7);
    for(const event of events.filter(item=>!item.all_day)){
      const start=new Date(event.start_at);const end=new Date(event.end_at);
      starts.push(start.getHours()*60+start.getMinutes());
      ends.push(end.toDateString()===start.toDateString()?end.getHours()*60+end.getMinutes():1440);
    }
    for(const block of blocks.filter(item=>item.status==='proposed'&&new Date(item.start_at)<weekEnd&&new Date(item.end_at)>weekStart)){
      const start=new Date(block.start_at);const end=new Date(block.end_at);
      starts.push(start.getHours()*60+start.getMinutes());
      ends.push(end.toDateString()===start.toDateString()?end.getHours()*60+end.getMinutes():1440);
    }
    if(!starts.length)return {start:8*60,end:18*60};
    return {start:Math.max(0,Math.floor(Math.min(...starts)/60)*60-60),end:Math.min(1440,Math.ceil(Math.max(...ends)/60)*60+60)};
  },[events,blocks,week]);
  const pixelsPerHour=36;const timelineHeight=(weekWindow.end-weekWindow.start)/60*pixelsPerHour;
  async function load(){setError('');try{const from=new Date(week);const to=new Date(week);to.setDate(to.getDate()+7);const [s,e,b,r]=await Promise.all([request<Status>('/calendar/status'),request<Event[]>(`/calendar/events?start=${encodeURIComponent(from.toISOString())}&end=${encodeURIComponent(to.toISOString())}`),request<Block[]>('/calendar/blocks'),request<Rule[]>('/schedule/event-rules')]);setStatus(s);setEvents(e);setBlocks(b);setRules(r)}catch(e){setError((e as Error).message)}}
  useEffect(()=>{void load()},[week]);
  useEffect(()=>{if(!projectId){setTasks([]);setTaskId('');return}request<Task[]>(`/projects/${projectId}/tasks`).then(setTasks).catch(()=>setTasks([]))},[projectId]);
  useEffect(()=>{const day=new Date();day.setDate(day.getDate()+1);day.setHours(0,0,0,0);const start=atTime(day,'09:00');const end=new Date(start.getTime()+60*60000);setStartAt(localDateTime(start));setEndAt(localDateTime(end))},[]);
  async function sync(){setBusy(true);setError('');setNotice('');try{const result=await request<{events:number;calendar_name:string}>('/calendar/sync',{method:'POST'});setNotice(`Synced ${result.events} events from ${result.calendar_name}.`);await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
  async function createBlock(e:React.FormEvent){e.preventDefault();if(!title.trim()||!startAt||!endAt)return;setBusy(true);setError('');setNotice('');try{await request('/calendar/blocks',{method:'POST',body:JSON.stringify({title:title.trim(),reason:reason.trim(),start_at:new Date(startAt).toISOString(),end_at:new Date(endAt).toISOString(),project_id:projectId?Number(projectId):null,task_id:taskId?Number(taskId):null})});setTitle('');setReason('');setTaskId('');setNotice('Work block proposed. It will be added to your calendar after approval.');await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
  async function resolveBlock(id:number,approved:boolean){setBusy(true);setError('');setNotice('');try{await request(`/calendar/blocks/${id}/resolve`,{method:'POST',body:JSON.stringify({approved})});setNotice(approved?'Work block added to your calendar.':'Work block dismissed.');await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
  async function saveRule(event:Event,changes:{important?:boolean;project_id?:number|null}){const current=rules.find(rule=>rule.title_key===ruleKey(event.title));try{await request('/schedule/event-rules',{method:'POST',body:JSON.stringify({title:event.title,important:changes.important??current?.important??false,project_id:changes.project_id!==undefined?changes.project_id:current?.project_id??null})});setRules(await request<Rule[]>('/schedule/event-rules'))}catch(e){setError((e as Error).message)}}
  const selectedRule=selected?rules.find(rule=>rule.title_key===ruleKey(selected.title)):undefined;
  const proposals=blocks.filter(b=>b.status==='proposed');
  return <div className="calendar-page">
    <div className="page-heading"><div><span className="eyebrow">PHASE 4 · YOUR TIME, AT A GLANCE</span><h1>Calendar</h1><p className="muted">See your week, protect available time, and approve crew suggestions.</p></div><button className="primary" onClick={sync} disabled={busy||!status?.configured}><RefreshCw size={14}/> Sync calendar</button></div>
    {error&&<div className="phase3-alert error">{error}</div>}{notice&&<div className="phase3-alert">{notice}</div>}
    {!status?.configured&&<section className="panel calendar-connect"><CalendarDays size={20}/><div><b>Connect your iCloud calendar</b><span>Add your Apple ID and an app-specific password to <code>backend/.env</code>, then restart Starship. The setup details are in the README.</span></div></section>}
    {status?.configured&&<div className="calendar-sync-meta"><span className="online-dot"/> Reading {status.read_calendar_names==='*'?'all calendars':status.read_calendar_names}<span>·</span><span>Writing approved blocks to {status.write_calendar_name}</span><span>·</span><span>{status.last_synced_at?`Last synced ${new Date(status.last_synced_at).toLocaleString()}`:'Not synced yet'}</span><span>·</span><span>{status.timezone}</span></div>}
    <section className="panel week-panel"><div className="week-heading"><div><span className="eyebrow">YOUR SCHEDULE</span><h2>{days[0].toLocaleDateString([],{month:'long',day:'numeric'})} – {days[6].toLocaleDateString([],{month:'long',day:'numeric',year:'numeric'})}</h2></div><div className="week-controls"><button className="secondary" aria-label="Previous week" onClick={()=>setWeek(prev=>{const d=new Date(prev);d.setDate(d.getDate()-7);return d})}><ArrowLeft size={14}/></button><button className="secondary" onClick={()=>setWeek(mondayOf(new Date()))}>Today</button><button className="secondary" aria-label="Next week" onClick={()=>setWeek(prev=>{const d=new Date(prev);d.setDate(d.getDate()+7);return d})}><ArrowRight size={14}/></button></div></div>
      <div className="week-days">{days.map(day=>{
        const key=day.toLocaleDateString();
        const dayEvents=events.filter(item=>new Date(item.start_at).toLocaleDateString()===key);
        const allDayEvents=dayEvents.filter(item=>item.all_day);
        const dayBlocks=blocks.filter(item=>item.status==='proposed'&&new Date(item.start_at).toLocaleDateString()===key);
        const timedItems:TimedItem[]=[...dayEvents.filter(item=>!item.all_day).map(item=>({id:`event-${item.id}`,title:item.title,calendar_name:item.calendar_name,color:item.calendar_color,start:item.start_at,end:item.end_at,event:item})),...dayBlocks.map(item=>({id:`block-${item.id}`,title:item.title,calendar_name:'Starship proposal',color:'#d6b969',start:item.start_at,end:item.end_at,pending:true}))];
        const placed=placeOverlaps(timedItems,day,weekWindow.start,weekWindow.end,pixelsPerHour);
        const working=status?.working_hours.days.includes(day.getDay()===0?7:day.getDay());
        const workStart=Math.max(weekWindow.start,minuteOfDay(status?.working_hours.start||'09:00'));const workEnd=Math.min(weekWindow.end,minuteOfDay(status?.working_hours.end||'17:00'));
        const today=day.toDateString()===new Date().toDateString();
        const markerStep=(weekWindow.end-weekWindow.start)/60>14?3:2;
        const hours=Array.from({length:Math.floor((weekWindow.end-weekWindow.start)/60/markerStep)+1},(_,index)=>Math.ceil(weekWindow.start/60)+index*markerStep).filter(hour=>hour<=Math.floor(weekWindow.end/60));
        if(hours[hours.length-1]!==weekWindow.end/60)hours.push(weekWindow.end/60);
        return <article className={'week-day timeline-day '+(today?'is-today':'')} key={key}>
          <div className="week-day-head"><span>{day.toLocaleDateString([],{weekday:'short'})}</span><b>{day.getDate()}</b></div>
          {allDayEvents.length>0&&<div className="all-day-events">{allDayEvents.map(item=><div className="all-day-event" key={item.id} title={`${item.title} · ${item.calendar_name}`} style={{borderLeftColor:item.calendar_color||undefined}}><i style={{backgroundColor:item.calendar_color||'#91b18a'}}/>{item.title}</div>)}</div>}
          <div className="day-timeline" style={{height:`${timelineHeight}px`}}>
            {working&&status&&workEnd>workStart&&<div className="working-band" style={{top:`${(workStart-weekWindow.start)/60*pixelsPerHour}px`,height:`${(workEnd-workStart)/60*pixelsPerHour}px`}}/>}
            {hours.map(hour=><div className="timeline-hour" key={hour} style={{top:`${(hour-weekWindow.start/60)*pixelsPerHour}px`}}><span>{String(hour===24?0:hour).padStart(2,'0')}:00</span></div>)}
            {placed.map(item=><div className={'timeline-event '+(item.pending?'timeline-proposal':'')+(item.event?' is-clickable':'')} key={item.id} role={item.event?'button':undefined} tabIndex={item.event?0:undefined} onClick={()=>item.event&&setSelected(item.event)} onKeyDown={e=>{if(item.event&&e.key==='Enter')setSelected(item.event)}} title={`${item.title} · ${item.calendar_name} · ${fmtTime(item.start)}–${fmtTime(item.end)}`} style={{top:item.top,height:item.height,left:`${item.left}%`,width:`${item.width}%`,borderLeftColor:item.color||'#91b18a','--event-colour':item.color||'#29372f'} as React.CSSProperties}>
              <b>{item.title}</b><span>{fmtTime(item.start)} – {fmtTime(item.end)}</span>
            </div>)}
            {!placed.length&&!allDayEvents.length&&<div className="day-clear timeline-clear">No events</div>}
          </div>
        </article>;
      })}</div>
    </section>
    {selected&&<section className="panel event-rule"><div className="phase3-title"><div><span className="eyebrow">{selected.calendar_name.toUpperCase()}</span><h2>{selected.title}</h2></div><button className="icon-btn" aria-label="Close" onClick={()=>setSelected(null)}><X size={16}/></button></div><p className="muted">These apply to every event with this name.</p><div className="event-rule-fields"><label className="check-label"><input type="checkbox" checked={!!selectedRule?.important} onChange={e=>void saveRule(selected,{important:e.target.checked})}/> Worth preparing for (shows under What matters now)</label><label>Counts towards<select value={selectedRule?.project_id??''} onChange={e=>void saveRule(selected,{project_id:e.target.value?Number(e.target.value):null})}><option value="">Match by name</option>{projects.map(project=><option key={project.id} value={project.id}>{project.title}</option>)}</select></label></div></section>}
    <div className="calendar-lower-grid"><section className="panel"><div className="phase3-title"><div><span className="eyebrow">MAKE SPACE FOR THE WORK</span><h2>Propose a work block</h2></div></div><form className="calendar-block-form" onSubmit={createBlock}><label>What will you work on?<input required maxLength={240} value={title} onChange={e=>setTitle(e.target.value)} placeholder="For example, polish the second lance mechanics"/></label><label>Project<select value={projectId} onChange={e=>{setProjectId(e.target.value);setTaskId('')}}><option value="">No linked project</option>{projects.map(project=><option key={project.id} value={project.id}>{project.title}</option>)}</select></label>{projectId&&<label>Task<select value={taskId} onChange={e=>setTaskId(e.target.value)}><option value="">No linked task</option>{tasks.filter(task=>task.status!=='done').map(task=><option key={task.id} value={task.id}>{task.title}</option>)}</select></label>}<div className="calendar-time-fields"><label>Starts<input type="datetime-local" required value={startAt} onChange={e=>setStartAt(e.target.value)}/></label><label>Ends<input type="datetime-local" required value={endAt} onChange={e=>setEndAt(e.target.value)}/></label></div><label>Why this time?<textarea rows={2} value={reason} onChange={e=>setReason(e.target.value)} placeholder="Optional context for this block"/></label><button className="primary" disabled={busy||!title.trim()}>Propose block</button></form></section>
    <section className="panel"><div className="phase3-title"><div><span className="eyebrow">YOUR APPROVAL</span><h2>Proposed work blocks</h2></div><span className="quiet-label">{proposals.length} PENDING</span></div>{proposals.length?proposals.map(block=><article className="calendar-proposal" key={block.id}><div><b>{block.title}</b><span>{new Date(block.start_at).toLocaleString([], {dateStyle:'medium',timeStyle:'short'})} – {new Date(block.end_at).toLocaleTimeString([],{timeStyle:'short'})}</span>{block.reason&&<p>{block.reason}</p>}<small>{block.created_by==='user'?'Your suggestion':'Suggested by '+block.created_by}</small></div><div className="calendar-proposal-actions"><button className="primary" disabled={busy||!status?.configured} onClick={()=>resolveBlock(block.id,true)}><Check size={13}/> Approve</button><button className="secondary" disabled={busy} onClick={()=>resolveBlock(block.id,false)}><X size={13}/> Dismiss</button></div></article>):<div className="task-empty">No work blocks are waiting for approval.</div>}</section></div>
  </div>;
}
