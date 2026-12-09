export async function request<T>(token:string,path:string,method='GET',body?:unknown,signal?:AbortSignal):Promise<T>{
 const controller=new AbortController();
 const abort=()=>controller.abort();
 if(signal?.aborted) abort(); else signal?.addEventListener('abort',abort,{once:true});
 const timeout=setTimeout(abort,20000);
 try{
 const res=await fetch('/api/v1'+path,{method,signal:controller.signal,headers:{Authorization:'Bearer '+token,...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
 if(!res.ok){const data=await res.json().catch(()=>null);throw new Error(typeof data?.detail==='string'?data.detail:'Request failed ('+res.status+').');}
 return res.status===204?undefined as T:await res.json() as T;
 }catch(e){if(controller.signal.aborted&&!signal?.aborted)throw new Error('Request timed out. Refresh records before retrying a change; it may already have been saved.');throw e;}finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort);}
}
export function errorText(e:unknown){return e instanceof Error?e.message:'Request failed.';}
