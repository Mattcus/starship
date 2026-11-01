import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Send, Users } from 'lucide-react';
import { ApprovalCard, ChatContent, ChatProject, useChatTasks } from './ChatContent';

type CrewMember = { id:number; name:string; role:string; active:boolean; avatar?:string };
type TeamMessage = { id:number; role:string; speaker:string; content:string; provider:string; model_name:string; approval_action:string; approval_status:string; created_at:string };
type Request = <T>(path:string, init?:RequestInit)=>Promise<T>;

function displayedMessage(message:TeamMessage, crew:CrewMember[]) {
  const members=Array.isArray(crew)?crew.filter(member=>member&&typeof member.name==='string'):[];
  let speaker=typeof message?.speaker==='string'&&message.speaker.trim()?message.speaker:(members.find(member=>member.active)?.name||'The Crew');
  let content=typeof message?.content==='string'?message.content:'';
  if(speaker==='The Bridge'){
    const legacy=content.match(/^\s*NAME\s*:\s*([\s\S]*)$/i);
    if(legacy){
      content=legacy[1].trim();
      const named=members.find(member=>content.slice(0,member.name.length).toLowerCase()===member.name.toLowerCase()&&/^\s*[:—-]\s*/.test(content.slice(member.name.length)));
      if(named){speaker=named.name;content=content.slice(named.name.length).replace(/^\s*[:—-]\s*/,'')}
    }
    if(speaker==='The Bridge')speaker=members.find(member=>member.active)?.name||'The Crew';
  }
  return {speaker,content};
}

export default function TeamChat({crew, projects, request, onPrivateChat, onOpenProject, onChanged}:{crew:CrewMember[];projects:ChatProject[];request:Request;onPrivateChat:(member:CrewMember)=>void;onOpenProject:(id:number)=>void;onChanged:()=>void}) {
  const [messages,setMessages]=useState<TeamMessage[]>([]);
  const [draft,setDraft]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const endRef=useRef<HTMLDivElement>(null);
  const chatRevision=useRef(0);
  const safeCrew=Array.isArray(crew)?crew.filter(member=>member&&typeof member.name==='string'):[];
  const safeProjects=Array.isArray(projects)?projects.filter(project=>project&&Number.isFinite(project.id)&&typeof project.title==='string'):[];
  const tasks=useChatTasks(safeProjects,request);

  const load=async():Promise<TeamMessage[]|null>=>{const revision=chatRevision.current;try{const response=await request<unknown>('/team-chat');if(!Array.isArray(response))throw new Error('The crew chat returned an unexpected response. Refresh and try again.');const latest=response.filter((item:any)=>item&&typeof item==='object'&&typeof item.role==='string');if(revision===chatRevision.current)setMessages(latest);return latest;}catch(e){setError((e as Error).message);return null;}};
  useEffect(()=>{load();},[]);
  useEffect(()=>{endRef.current?.scrollIntoView({behavior:'smooth'});},[messages,busy]);

  async function sendMessage(e:React.FormEvent){
    e.preventDefault(); const content=draft.trim(); if(!content||busy)return;
    chatRevision.current+=1;
    setBusy(true);setError('');setDraft('');
    const optimistic:TeamMessage={id:-Date.now(),role:'user',speaker:'You',content,provider:'',model_name:'',approval_action:'',approval_status:'',created_at:new Date().toISOString()};
    setMessages(current=>[...current,optimistic]);
    try{const response=await request<unknown>('/team-chat',{method:'POST',body:JSON.stringify({content,mode:'roundtable'})});if(!Array.isArray(response))throw new Error('The crew chat returned an unexpected response. Refresh and try again.');const latest=response.filter((message:any)=>message&&typeof message==='object'&&(message.role==='user'||(typeof message.content==='string'&&message.content.trim())||message.approval_action));setMessages(latest);onChanged();}
    catch(e){setError((e as Error).message);setDraft(content);const latest=await load();if(!latest||!latest.some(message=>message.role==='user'&&message.content===content))setMessages(current=>current.some(message=>message.id===optimistic.id)?current:[...current,optimistic]);}
    finally{setBusy(false);}
  }
  async function resolve(id:number,approved:boolean){
    setBusy(true);setError('');
    try{await request(`/team-chat/approvals/${id}`,{method:'POST',body:JSON.stringify({approved})});await load();if(approved)onChanged();}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  }

  return <section className="chat-panel team-chat-panel">
    <div className="team-chat-head"><span className="team-chat-mark"><Users size={18}/></span><div><b>Crew chat</b><small>The right people for the conversation</small></div><span className="chat-head-spacer"/><span className="chat-lock">CREW ROOM</span></div>
    <div className="chat-messages team-chat-messages">
      {!messages.length&&!busy&&<div className="chat-welcome"><span className="empty-orbit"><Users size={19}/></span><b>Your crew is here</b><span>Ask the team. The members with useful input will reply in their own roles. Changes wait for your approval.</span></div>}
      {messages.filter(message=>message.role==='user'||(typeof message.content==='string'&&message.content.trim())||message.approval_action).map(m=>{let action:any=null;try{action=m.approval_action?JSON.parse(m.approval_action):null}catch{}const {speaker,content:displayContent}=displayedMessage(m,safeCrew);const namedMember=safeCrew.find(c=>c.name.toLowerCase()===speaker.toLowerCase());const memberIndex=namedMember?safeCrew.indexOf(namedMember)%5:0;
        return <div key={m.id} className={'chat-message '+(m.role==='user'?'from-user':'from-crew')}>
          <div className="team-message-label">{m.role==='user'?<span className="message-label">YOU</span>:<><span className={`avatar roundtable-avatar portrait-tone-${memberIndex}`}>{speaker.slice(0,1).toUpperCase()}</span><span className="speaker-identity"><span className="message-label">{speaker.toUpperCase()}</span>{namedMember&&<small>{namedMember.role}</small>}</span></>}{namedMember&&<button className="private-chat-link" onClick={()=>onPrivateChat(namedMember)}>Private chat <ArrowUpRight size={12}/></button>}</div>
          <div className="message-bubble"><ChatContent text={displayContent} projects={safeProjects} tasks={tasks} onOpenProject={onOpenProject}/>
            {action&&<ApprovalCard action={action} status={m.approval_status} busy={busy} projects={safeProjects} tasks={tasks} onResolve={approved=>resolve(m.id,approved)} onOpenProject={onOpenProject}/>}
          </div>{m.provider&&<small className="message-meta">{m.provider} · {m.model_name}</small>}
        </div>;
      })}
      {busy&&<div className="typing-indicator">The crew is thinking<span> · · ·</span></div>}<div ref={endRef}/>
    </div>
    {error&&<div className="chat-error">{error}</div>}
    <form className="chat-compose" onSubmit={sendMessage}><textarea value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Ask the crew anything..." rows={2} disabled={busy}/><button className="primary send-button" disabled={busy||!draft.trim()} aria-label="Send to team"><Send size={16}/></button><small>Ask the crew to create or edit a project, task, crew profile, or calendar event. Changes will appear here for your approval.</small></form>
  </section>;
}
