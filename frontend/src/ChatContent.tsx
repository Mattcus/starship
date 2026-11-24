import React, { useEffect, useState } from 'react';
import { ArrowUpRight, Anchor, Check, CircleHelp, Plus, Sparkles, X } from 'lucide-react';

export type ChatProject = {id:number; title:string; status:string; progress:number};
export type ChatTask = {id:number; project_id:number; title:string; status:string; due_date:string|null};
type Request = <T>(path:string, init?:RequestInit)=>Promise<T>;

export function useChatTasks(projects:ChatProject[], request:Request) {
  const [tasks,setTasks]=useState<ChatTask[]>([]);
  // One request for every task, refreshed when the project list changes.
  useEffect(()=>{let live=true;request<ChatTask[]>('/tasks').then(rows=>{if(live)setTasks(Array.isArray(rows)?rows:[])}).catch(()=>undefined);return()=>{live=false}},[projects,request]);
  return tasks;
}

function renderInline(text:string,keyPrefix:string) {
  const parts:React.ReactNode[]=[];
  const pattern=/((?:\[[^\]]+\])\(https?:\/\/[^)\s]+\)|`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|~~[^~]+~~|(?<!\*)\*[^*\n]+\*(?!\*)|(?<!_)_[^_\n]+_(?!_))/g;
  let cursor=0;let match:RegExpExecArray|null;
  while((match=pattern.exec(text))){
    if(match.index>cursor)parts.push(text.slice(cursor,match.index));
    const token=match[0];const inner=token.slice(token.startsWith('**')||token.startsWith('__')?2:1,-(token.startsWith('**')||token.startsWith('__')?2:1));
    const link=token.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
    if(link)parts.push(<a key={`${keyPrefix}-${match.index}`} href={link[2]} target="_blank" rel="noreferrer">{link[1]}</a>);
    else if(token.startsWith('**')||token.startsWith('__'))parts.push(<strong key={`${keyPrefix}-${match.index}`}>{inner}</strong>);
    else if(token.startsWith('~~'))parts.push(<del key={`${keyPrefix}-${match.index}`}>{inner}</del>);
    else if(token.startsWith('`'))parts.push(<code key={`${keyPrefix}-${match.index}`}>{inner}</code>);
    else parts.push(<em key={`${keyPrefix}-${match.index}`}>{inner}</em>);
    cursor=match.index+token.length;
  }
  if(cursor<text.length)parts.push(text.slice(cursor));
  return parts;
}

function renderMarkdown(text:string) {
  const lines=text.replace(/\r/g,'').split('\n');
  const blocks:React.ReactNode[]=[];let i=0;
  const isBlockStart=(line:string)=>/^\s{0,3}(?:#{1,4}\s|[-*+]\s+|\d+[.)]\s+|>\s?|(?:---+|___+|\*\*\*+)\s*$)/.test(line);
  while(i<lines.length){
    const line=lines[i];
    if(!line.trim()){i++;continue;}
    const heading=line.match(/^\s{0,3}(#{1,4})\s+(.+?)\s*#*\s*$/);
    if(heading){const Tag=`h${heading[1].length}` as 'h1'|'h2'|'h3'|'h4';blocks.push(<Tag key={`h-${i}`}>{renderInline(heading[2],`h-${i}`)}</Tag>);i++;continue;}
    if(/^\s{0,3}(?:---+|___+|\*\*\*+)\s*$/.test(line)){blocks.push(<hr key={`hr-${i}`}/>);i++;continue;}
    const listStart=line.match(/^\s{0,3}([-*+]\s+|\d+[.)]\s+)/);
    if(listStart){const ordered=/^\s{0,3}\d/.test(line);const items:React.ReactNode[]=[];while(i<lines.length){const item=lines[i].match(/^\s{0,3}(?:([-*+]\s+)|(\d+[.)]\s+))(.+)$/);if(!item||Boolean(item[2])!==ordered)break;items.push(<li key={`li-${i}`}>{renderInline(item[3],`li-${i}`)}</li>);i++;}blocks.push(ordered?<ol key={`ol-${i}`}>{items}</ol>:<ul key={`ul-${i}`}>{items}</ul>);continue;}
    if(/^\s{0,3}>/.test(line)){const quote:string[]=[];while(i<lines.length&&/^\s{0,3}>/.test(lines[i]))quote.push(lines[i++].replace(/^\s{0,3}>\s?/,''));blocks.push(<blockquote key={`q-${i}`}>{quote.map((part,index)=><p key={`qp-${i}-${index}`}>{renderInline(part,`q-${i}-${index}`)}</p>)}</blockquote>);continue;}
    const paragraph=[line.trim()];i++;while(i<lines.length&&lines[i].trim()&&!isBlockStart(lines[i]))paragraph.push(lines[i++].trim());blocks.push(<p key={`p-${i}`}>{paragraph.map((part,index)=><React.Fragment key={index}>{index>0&&' '}{renderInline(part,`p-${i}-${index}`)}</React.Fragment>)}</p>);
  }
  return blocks;
}

export function ChatContent({text,projects,tasks,onOpenProject}:{text?:string|null;projects?:ChatProject[];tasks?:ChatTask[];onOpenProject:(id:number)=>void}) {
  text=typeof text==='string'?text:'';
  projects=Array.isArray(projects)?projects.filter(project=>project&&typeof project.title==='string'):[];
  tasks=Array.isArray(tasks)?tasks.filter(task=>task&&typeof task.title==='string'):[];
  const lowered=text.toLocaleLowerCase();
  const mentionedProjects=projects.filter(project=>project.title.trim().length>1&&lowered.includes(project.title.toLocaleLowerCase()));
  const mentionedTasks=tasks.filter(task=>task.title.trim().length>=6&&lowered.includes(task.title.toLocaleLowerCase()));
  const parents=new Set(mentionedTasks.map(task=>task.project_id));
  const projectCards=mentionedProjects.filter(project=>!parents.has(project.id));
  const hasReferences=projectCards.length||mentionedTasks.length;
  return <>
    <div className="chat-rich-text">{renderMarkdown(text)}</div>
    {!!hasReferences&&<div className="chat-reference-list" aria-label="Starship records mentioned">
      {projectCards.map(project=><button className="chat-reference-card" key={`project-${project.id}`} onClick={()=>onOpenProject(project.id)}>
        <span className="reference-icon"><Anchor size={15}/></span><span className="reference-copy"><small>PROJECT · {project.status.toUpperCase()}</small><b>{project.title}</b><span>{project.progress}% complete</span></span><ArrowUpRight size={14}/>
      </button>)}
      {mentionedTasks.map(task=>{const project=projects.find(item=>item.id===task.project_id);return <button className="chat-reference-card task-reference" key={`task-${task.id}`} onClick={()=>project&&onOpenProject(project.id)} disabled={!project}>
        <span className={'reference-icon task-check '+(task.status==='done'?'completed':'')}>{task.status==='done'?<Check size={14}/>:<span/>}</span><span className="reference-copy"><small>TASK{project?` · ${project.title}`:''}</small><b>{task.title}</b><span>{task.status.replaceAll('_',' ')}{task.due_date?` · due ${task.due_date}`:''}</span></span><ArrowUpRight size={14}/>
      </button>})}
    </div>}
  </>;
}

type PlanItem={id:string;kind:'commitment'|'block'|'note';title:string;checked?:boolean;when?:string;warning?:string;project?:string;result?:'done'|'skipped'|'failed';error?:string};
const PLAN_KINDS:Record<PlanItem['kind'],string>={commitment:'Mission',block:'Calendar',note:'Project note'};

function PlanCard({args,status,busy,onResolve}:{args:any;status:string;busy:boolean;onResolve:(approved:boolean,selected?:string[])=>void}) {
  const items:PlanItem[]=Array.isArray(args.items)?args.items:[];
  const [picked,setPicked]=useState<string[]>(()=>items.filter(item=>item.checked).map(item=>item.id));
  const pending=status==='pending';
  const failed=items.filter(item=>item.result==='failed');
  const toggle=(id:string)=>setPicked(current=>current.includes(id)?current.filter(item=>item!==id):[...current,id]);
  return <div className="approval-card plan-card">
    <div className="approval-card-heading"><span className="approval-card-icon"><Check size={14}/></span><span><small>PLAN PROPOSED</small><b>Your plan for {args.label||args.date}</b></span></div>
    {Array.isArray(args.fixed)&&args.fixed.length>0&&<div className="plan-fixed"><small>Already on your calendar</small>{args.fixed.map((item:any,index:number)=><span key={index}>{item.when} · {item.title}</span>)}</div>}
    <div className="plan-items">{items.map(item=>{const shown=pending?picked.includes(item.id):item.result==='done';return <label key={item.id} className={'plan-item '+(item.result||'')}>
      <input type="checkbox" checked={shown} disabled={!pending||busy} onChange={()=>toggle(item.id)}/>
      <span><small>{PLAN_KINDS[item.kind]}{item.when?` · ${item.when}`:''}{item.project?` · ${item.project}`:''}</small><b>{item.title}</b>
        {item.warning&&pending&&<em>{item.warning}</em>}{item.result==='failed'&&<em>Not added: {item.error}</em>}</span>
    </label>})}</div>
    {Array.isArray(args.warnings)&&args.warnings.length>0&&<ul className="plan-warnings">{args.warnings.map((item:string,index:number)=><li key={index}>{item}</li>)}</ul>}
    {pending?<div className="approval-actions"><button disabled={busy||!picked.length} className="btn btn-primary btn-sm" onClick={()=>onResolve(true,picked)}><Check size={14}/> Approve {picked.length} {picked.length===1?'item':'items'}</button><button disabled={busy} className="btn btn-sm" onClick={()=>onResolve(false)}>Dismiss</button></div>
      :<span className={'approval-state '+status}>{status==='approved'?(failed.length?`Saved, except ${failed.length} ${failed.length===1?'item':'items'} above`:'Approved and saved'):'Dismissed'}</span>}
  </div>;
}

type UpdateItem={id:string;type:string;summary:string;details:[string,string][];warning:string;status:string;error:string;note?:string;quote:string};
const UPDATE_STATE:Record<string,string>={approved:'Saved',dismissed:'Dismissed',replaced:'Replaced below',failed:'Didn’t go through'};

/** A big Main Chat update, split into changes that are approved one at a time or all together. */
function UpdateCard({args,status,busy,onResolve}:{args:any;status:string;busy:boolean;onResolve:(approved:boolean,selected?:string[])=>void}) {
  const items:UpdateItem[]=Array.isArray(args.items)?args.items:[];
  const ready=items.filter(item=>item.status==='pending'||item.status==='failed');
  const waiting=status==='pending';
  return <div className="approval-card update-card">
    <div className="approval-card-heading"><span className="approval-card-icon"><Check size={14}/></span><span><small>{items.length} {items.length===1?'CHANGE':'CHANGES'} TO CHECK</small><b>{waiting?'Approve the ones I got right':'All dealt with'}</b></span></div>
    {Array.isArray(args.approved_before)&&args.approved_before.length>0&&<p className="update-before">Already saved: {args.approved_before.join(' · ')}</p>}
    <div className="update-items">{items.map(item=><div key={item.id} className={'update-item is-'+item.status}>
      <div className="update-item-main">
        <b>{item.summary}</b>
        {item.details.length>0&&<span className="update-details">{item.details.map(([label,value])=><span key={label}><small>{label}</small> {value}</span>)}</span>}
        {item.quote&&<q>{item.quote}</q>}
        {item.warning&&(item.status==='pending'||item.status==='needs_info')&&<em className={item.status==='needs_info'?'is-question':''}>{item.status==='needs_info'&&<CircleHelp size={13}/>} {item.warning}</em>}
        {item.status==='failed'&&<em>{item.error}</em>}
        {item.status==='approved'&&item.note&&<em className="is-note">{item.note}</em>}
      </div>
      {(item.status==='pending'||item.status==='failed'||item.status==='needs_info')&&waiting?<div className="update-item-actions">
        {item.status!=='needs_info'&&<button disabled={busy} className="btn btn-primary btn-sm" onClick={()=>onResolve(true,[item.id])}><Check size={14}/> {item.status==='failed'?'Try again':'Approve'}</button>}
        <button disabled={busy} className="btn btn-sm btn-quiet" aria-label={`Dismiss ${item.summary}`} onClick={()=>onResolve(false,[item.id])}><X size={14}/></button>
      </div>:<span className={'update-state is-'+item.status}>{item.status==='approved'&&<Check size={13}/>}{UPDATE_STATE[item.status]||''}</span>}
    </div>)}</div>
    {waiting&&<div className="approval-actions">
      {ready.length>1&&<button disabled={busy} className="btn btn-primary btn-sm" onClick={()=>onResolve(true)}><Check size={14}/> Approve all {ready.length}</button>}
      <span className="update-hint">Something wrong? Just reply and say what to fix.</span>
    </div>}
  </div>;
}

export function ApprovalCard({action,status,busy,projects,tasks,onResolve,onOpenProject}:{action:any;status:string;busy:boolean;projects:ChatProject[];tasks:ChatTask[];onResolve:(approved:boolean,selected?:string[])=>void;onOpenProject:(id:number)=>void}) {
  const args=action?.arguments||{};
  const tool=String(action?.tool||'');
  if(tool==='plan_day')return <PlanCard args={args} status={status} busy={busy} onResolve={onResolve}/>;
  if(tool==='update_batch')return <UpdateCard args={args} status={status} busy={busy} onResolve={onResolve}/>;
  if(args.suggested||tool==='activate_opportunity'){
    const quest=projects.find(item=>item.id===Number(args.project_id));
    const heading=tool==='activate_opportunity'?`Apply for ${args.title}`:args.title;
    return <div className="approval-card suggestion-card"><div className="approval-card-heading"><span className="approval-card-icon"><Sparkles size={14}/></span><span><small>SUGGESTION</small><b>{heading}</b></span></div>
      <p className="approval-description">{tool==='activate_opportunity'?'Becomes a mission with its steps, in a side quest of its own. You can move it to another quest later.':`A new mission in ${quest?.title||'this quest'}${args.due_date?`, due ${new Date(args.due_date+'T00:00').toLocaleDateString(undefined,{weekday:'short',day:'numeric',month:'short'})}`:''}.`}</p>
      {status==='pending'?<div className="approval-actions"><button disabled={busy} className="btn btn-primary btn-sm" onClick={()=>onResolve(true)}><Plus size={14}/> Make this a mission</button><button disabled={busy} className="btn btn-sm btn-quiet" onClick={()=>onResolve(false)}>Not now</button></div>
        :<span className={'approval-state '+status}>{status==='approved'?'Added as a mission':'Left for now'}</span>}
    </div>;
  }
  const task=tool==='update_project_task'?tasks.find(item=>item.id===Number(args.task_id)):undefined;
  const batchUpdates=tool==='update_projects'&&Array.isArray(args.updates)?args.updates:[];
  const projectId=tool==='update_project'||tool==='create_project_task'||tool==='approve_calendar_block'||tool==='record_received_income'?Number(args.project_id):task?.project_id;
  const project=projects.find(item=>item.id===projectId);
  const extra:Record<string,[string,string]>={
    set_commitment:['COMMITMENT',`${args.title}${args.for_date?` · ${args.for_date}`:''}`],
    update_commitment:['COMMITMENT UPDATE',`Mark ${args.status}`],
    create_goal:['NEW GOAL',args.title],
    update_goal:['GOAL UPDATE',`Goal #${args.goal_id}`],
    record_invoice:['INVOICE',`${new Intl.NumberFormat(undefined,{style:'currency',currency:'AUD'}).format(Number(args.amount)||0)} · ${projects.find(item=>item.id===Number(args.project_id))?.title||'project'}`],
    bring_in_crew:['MOVE TO MAIN CHAT',args.summary||'Bring in teammates'],
    add_opportunity:['OPPORTUNITY',args.title],
  };
  if(extra[tool]){const [kind,heading]=extra[tool];const fields=tool==='update_goal'?args.changes||{}:tool==='create_goal'?{area:args.area,why:args.why,target_date:args.target_date,target:args.target_value}:tool==='record_invoice'?{title:args.title,due:args.due_on}:tool==='add_opportunity'?{organisation:args.organisation,stage:args.pipeline_stage,closes:args.deadline,summary:args.description}:{};
    return <div className="approval-card"><div className="approval-card-heading"><span className="approval-card-icon"><Check size={14}/></span><span><small>{kind} PROPOSED</small><b>{heading}</b></span></div>
      {Object.entries(fields).filter(([,value])=>value!==undefined&&value!==null&&value!=='').length>0&&<dl className="approval-change-list">{Object.entries(fields).filter(([,value])=>value!==undefined&&value!==null&&value!=='').map(([key,value])=><div key={key}><dt>{key.replaceAll('_',' ')}</dt><dd>{String(value)}</dd></div>)}</dl>}
      {status==='pending'?<div className="approval-actions"><button disabled={busy} className="btn btn-primary btn-sm" onClick={()=>onResolve(true)}><Check size={14}/> Approve</button><button disabled={busy} className="btn btn-sm" onClick={()=>onResolve(false)}>Dismiss</button></div>:<span className={'approval-state '+status}>{status==='approved'?(tool==='bring_in_crew'?'Moved to Main Chat':'Approved and saved'):'Dismissed'}</span>}
    </div>;}
  const label=tool==='record_received_income'?'RECEIVED PAYMENT':tool==='approve_calendar_block'?'CALENDAR EVENT':tool.includes('crew_member')?'CREW PROFILE':tool.includes('project_task')?'PROJECT TASK':tool==='create_project'?'NEW PROJECT':tool==='update_projects'?'PROJECT UPDATES':'PROJECT UPDATE';
  const title=tool==='record_received_income'?`${new Intl.NumberFormat(undefined,{style:'currency',currency:'AUD'}).format(Number(args.amount)||0)} · ${project?.title||`Project #${args.project_id}`}`:tool==='approve_calendar_block'?args.title:tool==='create_project'?args.title:tool==='update_projects'?`${batchUpdates.length} project records`:tool==='update_project'?project?.title||`Project #${args.project_id}`:tool==='create_project_task'?args.title:tool==='update_project_task'?task?.title||`Task #${args.task_id}`:tool==='create_crew_member'?args.name:tool==='update_crew_member'?`Crew member #${args.member_id}`:'Calendar block';
  const changes=tool==='update_project'||tool==='update_project_task'||tool==='update_crew_member'?args.changes||{}:{};
  const pretty=(key:string)=>key.replaceAll('_',' ').replace(/\b\w/g,char=>char.toUpperCase());
  const workTypeLabels:Record<string,string>={commission:'Paid commission',personal:'Personal project',other:'Other creative work',unspecified:'Not set'};
  return <div className="approval-card">
    <div className="approval-card-heading"><span className="approval-card-icon"><Check size={14}/></span><span><small>{label} PROPOSED</small><b>{title}</b></span></div>
    {(args.description||args.reason)&&<p className="approval-description">{args.description||args.reason}</p>}
    {tool==='record_received_income'&&<dl className="approval-change-list"><div><dt>Project</dt><dd>{project?.title||`Project #${args.project_id}`}</dd></div><div><dt>Received</dt><dd>{args.received_on}</dd></div><div><dt>Type</dt><dd>{String(args.receipt_type||'payment').replaceAll('_',' ')}</dd></div>{args.note&&<div><dt>Note</dt><dd>{args.note}</dd></div>}</dl>}
    {tool==='create_project'&&<><div className="approval-change-list"><div><dt>Work type</dt><dd>{workTypeLabels[args.work_type]||'Not set'}</dd></div><div><dt>Scope</dt><dd>{args.scope_status==='open_ended'?'Open-ended':args.scope_status==='defined'?'Finite':'Needs clarification'}</dd></div><div><dt>Priority</dt><dd>{args.priority||'Medium (assumed)'}</dd></div><div><dt>Deadline</dt><dd>{args.deadline||'None assumed'}</dd></div></div>{args.notes&&<p className="approval-description">{args.notes}</p>}</>}
    {tool==='create_project'&&Array.isArray(args.initial_tasks)&&args.initial_tasks.length>0&&<div className="approval-initial-tasks"><b>Tasks to add ({args.initial_tasks.length})</b><ul>{args.initial_tasks.filter((item:any)=>item&&typeof item.title==='string').map((item:any,index:number)=><li key={`${index}-${item.title}`}>{item.title}{item.section?` · ${item.section}`:''}{item.due_date?` · due ${item.due_date}`:''}</li>)}</ul></div>}
    {batchUpdates.map((update:any,index:number)=>{const linkedProject=projects.find(item=>item.id===Number(update.project_id));return <div className="approval-batch-item" key={`${update.project_id}-${index}`}><b>{linkedProject?.title||`Project #${update.project_id}`}</b><dl className="approval-change-list">{Object.entries(update.changes||{}).map(([key,value])=><div key={key}><dt>{pretty(key)}</dt><dd>{String(value??'—')}</dd></div>)}</dl>{linkedProject&&<button className="approval-project-link" onClick={()=>onOpenProject(linkedProject.id)}><Anchor size={13}/> Open {linkedProject.title}<ArrowUpRight size={12}/></button>}</div>})}
    {Object.keys(changes).length>0&&<dl className="approval-change-list">{Object.entries(changes).map(([key,value])=><div key={key}><dt>{pretty(key)}</dt><dd>{String(value??'—')}</dd></div>)}</dl>}
    {project&&<button className="approval-project-link" onClick={()=>onOpenProject(project.id)}><Anchor size={13}/> {project.title}<ArrowUpRight size={12}/></button>}
    {status==='pending'?<div className="approval-actions"><button disabled={busy} className="btn btn-primary btn-sm" onClick={()=>onResolve(true)}><Check size={14}/> Approve</button><button disabled={busy} className="btn btn-sm" onClick={()=>onResolve(false)}>Dismiss</button></div>:<span className={'approval-state '+status}>{status==='approved'?'Approved and saved':'Dismissed'}</span>}
  </div>;
}
