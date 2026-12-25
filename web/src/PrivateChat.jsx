import React, {useEffect, useRef, useState} from 'react';
import './private-chat.css';

export default function PrivateChat({api, userId, initialPeerId}) {
  const [contacts, setContacts] = useState([]);
  const [peer, setPeer] = useState(initialPeerId ?? null);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState('');
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const apiRef = useRef(api);
  apiRef.current = api;
  const generation = useRef(0);
  const list = useRef(null);
  const currentMessages = useRef([]);
  const loading = useRef(false);
  const sending = useRef(false);
  const activePeer = useRef(peer);
  activePeer.current = peer;
  const merge = (incoming, older, hasMore) => {
    const old = currentMessages.current;
    const overlap = incoming.some(m => old.some(p => p.id === m.id));
    const reset = !older && (!overlap || incoming.length === 0);
    const next = new Map((reset ? [] : old).map(m => [m.id,m]));
    incoming.forEach(m => next.set(m.id,m));
    const combined = [...next.values()].sort((a,b)=>a.id-b.id);
    currentMessages.current=combined;setMessages(combined);
    if(older || reset)setMore(hasMore);
  };
  useEffect(() => {
    const ctl = new AbortController();
    let inflight = false;
    const load = async () => {
      if (ctl.signal.aborted || inflight || document.visibilityState !== 'visible') return;
      inflight=true;
      try {
        const data=await apiRef.current('/v3/private-chat/contacts',{signal:ctl.signal});
        if(!ctl.signal.aborted){
          setContacts(data);
          if(activePeer.current!=null&&!data.some(p=>p.id===activePeer.current)){
            setPeer(null);setError('This conversation is no longer available.');
          }
        }
      }catch(e){if(!ctl.signal.aborted)setError(e.message);}
      finally{inflight=false;}
    };
    load();const timer=setInterval(load,8000);
    document.addEventListener('visibilitychange',load);
    return ()=>{ctl.abort();clearInterval(timer);document.removeEventListener('visibilitychange',load)};
  },[userId]);
  useEffect(() => {
    const seq=++generation.current;
    const ctl=new AbortController();
    currentMessages.current=[];setMessages([]);setMore(false);setBlocked(false);setDraft('');setError('');setBusy(false);
    loading.current=false;sending.current=false;
    if(peer===null)return ()=>ctl.abort();
    async function poll() {
      if(ctl.signal.aborted||loading.current||document.visibilityState!=='visible')return;
      loading.current=true;
      try{
        const result=await apiRef.current('/v3/private-chat/'+peer+'/messages',{signal:ctl.signal});
        if(ctl.signal.aborted||generation.current!==seq)return;
        const nearBottom=!list.current||list.current.scrollHeight-list.current.scrollTop-list.current.clientHeight<100;
        merge(result.messages,false,result.has_more);
        setBlocked(false);setError('');
        if(nearBottom)requestAnimationFrame(()=>{if(list.current)list.current.scrollTop=list.current.scrollHeight});
        if(result.messages.some(m=>m.recipient_id===userId&&!m.read)){
          await apiRef.current('/v3/private-chat/'+peer+'/read',{method:'POST',body:JSON.stringify({up_to_id:result.messages.at(-1).id}),signal:ctl.signal});
        }
      }catch(e){
        if(!ctl.signal.aborted&&generation.current===seq){
          setError(e.message);setBlocked(true);currentMessages.current=[];setMessages([]);
        }
      }finally{if(generation.current===seq)loading.current=false;}
    }
    poll();const timer=setInterval(poll,5000);
    document.addEventListener('visibilitychange',poll);
    return()=>{ctl.abort();clearInterval(timer);document.removeEventListener('visibilitychange',poll);generation.current++};
  },[peer,userId]);
  async function earlier(){
    if(loading.current||!messages.length||peer===null)return;
    const seq=generation.current;loading.current=true;
    try{
      const beforeHeight=list.current?.scrollHeight??0;
      const result=await apiRef.current('/v3/private-chat/'+peer+'/messages?before_id='+messages[0].id);
      if(generation.current!==seq)return;
      merge(result.messages,true,result.has_more);
      requestAnimationFrame(()=>{if(list.current)list.current.scrollTop+=list.current.scrollHeight-beforeHeight});
    }catch(e){if(generation.current===seq)setError(e.message);}
    finally{if(generation.current===seq)loading.current=false;}
  }
  async function send(e){
    e.preventDefault();if(!draft.trim()||sending.current||blocked||peer===null)return;
    const seq=generation.current,text=draft.trim();sending.current=true;setBusy(true);setError('');
    try{
      const message=await apiRef.current('/v3/private-chat/'+peer+'/messages',{method:'POST',body:JSON.stringify({body:text})});
      if(generation.current!==seq)return;
      const rows=new Map(currentMessages.current.map(m=>[m.id,m]));rows.set(message.id,message);
      currentMessages.current=[...rows.values()].sort((a,b)=>a.id-b.id);setMessages(currentMessages.current);
      setDraft(previous=>previous.trim()===text?'':previous);
      requestAnimationFrame(()=>{if(list.current)list.current.scrollTop=list.current.scrollHeight});
    }catch(e){if(generation.current===seq)setError(e.message);}
    finally{if(generation.current===seq){sending.current=false;setBusy(false)}}
  }
  const selected=contacts.find(p=>p.id===peer);
  return <section className="private-chat-layout">
    <aside aria-label="Private conversations">
      <label htmlFor="private-chat-search">Residents</label>
      <input id="private-chat-search" placeholder="Search residents" value={search} onChange={e=>setSearch(e.target.value)}/>
      {contacts.filter(p=>(p.name+' '+p.property_name+' '+p.room).toLowerCase().includes(search.toLowerCase())).map(p=>
        <button type="button" className={'chat-contact'+(peer===p.id?' selected':'')} key={p.id}
          onClick={()=>setPeer(p.id)}><strong>{p.name}</strong><small>{p.property_name}{p.room?' · Room '+p.room:''}</small>
          <span>{p.last_message||'Start a conversation'}{p.unread>0&&<b className="chat-unread">{p.unread}</b>}</span></button>)}
      {!contacts.length&&<p>No active resident conversations.</p>}
    </aside>
    <div className="private-thread">
      {error&&<div role="alert" className="error">{error}</div>}
      {selected?<><header><h2>{selected.name}</h2><small>{selected.property_name} · Private conversation</small></header>
        <div className="private-messages" ref={list} aria-label="Messages">
          {more&&<button type="button" className="secondary" onClick={earlier}>Load earlier messages</button>}
          {!messages.length&&<p>No messages yet.</p>}
          {messages.map(m=><div className={'chat-bubble '+(m.sender_id===userId?'mine':'theirs')} key={m.id}>
            <span>{m.body}</span><small>{new Date(m.created_at).toLocaleString()}{m.sender_id===userId?(m.read?' · Read':' · Sent'):''}</small></div>)}
        </div>
        <form onSubmit={send} className="private-composer">
          <textarea aria-label="Private message" value={draft} onChange={e=>setDraft(e.target.value)} maxLength={2000} placeholder="Write a message" disabled={blocked}/>
          <button disabled={busy||blocked||!draft.trim()}>{busy?'Sending…':'Send'}</button>
        </form></>:<p className="private-select">Select a resident to start a private conversation.</p>}
    </div>
  </section>;
}
