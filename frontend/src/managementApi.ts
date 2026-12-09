export async function request<T>(token:string,path:string,method='GET',body?:unknown,signal?:AbortSignal):Promise<T>{
 const res=await fetch('/api/v1'+path,{method,signal,headers:{Authorization:'Bearer '+token,...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
 if(!res.ok){const data=await res.json().catch(()=>null);throw new Error(typeof data?.detail==='string'?data.detail:'Request failed ('+res.status+').');}
 return res.status===204?undefined as T:await res.json() as T;
}
export function errorText(e:unknown){return e instanceof Error?e.message:'Request failed.';}
