// One request at a time, only while the dashboard is visible.
export const OWNER_REFRESH_MS = 30000;
export function startBackgroundRefresh(task,{interval=OWNER_REFRESH_MS,win=window,doc=document}={}){
  let active=true, current=null;
  async function tick(){
    if(!active||doc.hidden||current)return;
    const request=new AbortController();current=request;
    try{await task(request.signal)}catch{/* A quiet refresh must not interrupt existing UI. */}
    finally{if(current===request)current=null;}
  }
  const timer=win.setInterval(tick,interval);
  win.addEventListener('focus',tick);doc.addEventListener('visibilitychange',tick);
  return ()=>{active=false;current?.abort();win.clearInterval(timer);win.removeEventListener('focus',tick);doc.removeEventListener('visibilitychange',tick);};
}
