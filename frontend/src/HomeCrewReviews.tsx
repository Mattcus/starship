import React, { useEffect, useState } from 'react';
import { ArrowUpRight, Sparkles, Users } from 'lucide-react';

type Review={id:number;title:string;message:string;kind:string;status:string;created_at:string;crew_member_id:number|null};
type Request=<T>(path:string,init?:RequestInit)=>Promise<T>;

export default function HomeCrewReviews({request,onInbox}:{request:Request;onInbox:()=>void}){
 const [reviews,setReviews]=useState<Review[]>([]);const [error,setError]=useState('');
 useEffect(()=>{
  let alive=true;
  const refresh=()=>request<Review[]>('/nudges').then(rows=>{if(alive){setReviews((Array.isArray(rows)?rows:[]).filter(row=>row?.kind==='crew_review').slice(0,3));setError('')}}).catch(e=>{if(alive)setError((e as Error).message)});
  refresh();
  const timer=window.setInterval(refresh,5*60*1000);
  const onFocus=()=>{if(document.visibilityState==='visible')refresh()};
  window.addEventListener('focus',onFocus);document.addEventListener('visibilitychange',onFocus);
  return()=>{alive=false;window.clearInterval(timer);window.removeEventListener('focus',onFocus);document.removeEventListener('visibilitychange',onFocus)};
 },[]);
 return <section className="home-reviews-block"><div className="home-reviews-heading"><div><span className="home-focus-kicker"><Users size={14}/> CREW SIGNAL</span><h2>Latest crew reviews</h2></div><button className="plain-link" onClick={onInbox}>All reminders <ArrowUpRight size={14}/></button></div>
  {error?<p className="muted">Crew reviews are temporarily unavailable.</p>:reviews.length?<div className="home-review-grid">{reviews.map((review,index)=><article className={`home-review-card review-tone-${index}`} key={review.id}><div><Sparkles size={15}/><small>{new Date(review.created_at).toLocaleString([], {weekday:'short',day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})}</small></div><h3>{review.title}</h3><p>{review.message}</p></article>)}</div>:<div className="home-review-empty">No crew reviews yet. New proactive reviews will appear here.</div>}
 </section>;
}
