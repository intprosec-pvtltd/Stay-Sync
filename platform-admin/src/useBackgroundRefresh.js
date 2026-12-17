import {useEffect,useRef} from 'react';
import {startBackgroundRefresh,OWNER_REFRESH_MS} from './background-refresh.mjs';
export function useBackgroundRefresh(task,enabled=true,scope='',interval=OWNER_REFRESH_MS){
  const latest=useRef(task);latest.current=task;
  useEffect(()=>{if(enabled)return startBackgroundRefresh(signal=>latest.current(signal),{interval});},[enabled,scope,interval]);
}
