import {useState,useEffect,type FormEvent} from 'react';
import Admin from './Admin';
import {request,errorText} from './managementApi';
export default function AdminPage(){
 const [email,setEmail]=useState(''),[password,setPassword]=useState(''),[token,setToken]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{if(!token)return;const t=setTimeout(()=>setToken(''),30*60*1000);return()=>clearTimeout(t);},[token]);
 async function login(e:FormEvent){e.preventDefault();setBusy(true);setError('');try{
 const identifier=email.trim();
 const loginEmail=identifier.includes('@')?identifier:identifier+'@gmail.com';
 const result=await request<{access_token:string}>('','/auth/login','POST',{email:loginEmail,password});
 const user=await request<{is_admin:boolean}>(result.access_token,'/auth/me');
 if(!user.is_admin){await fetch('/api/v1/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+result.access_token}}).catch(()=>{});throw new Error('Administrator access required.');}
 setToken(result.access_token);
 }catch(e){setError(errorText(e));}finally{setPassword('');setBusy(false);}}
 async function signOut(){await fetch('/api/v1/auth/logout',{method:'POST',headers:token?{Authorization:'Bearer '+token}:{}}).catch(()=>{});setToken('');}
 return <><header><a className="brand" href="/"><img className="brandicon" src="/nexora.svg" alt=""/> nexora.</a><a href="/dashboard">User workspace</a>{token&&<button onClick={()=>void signOut()}>Sign out</button>}</header><main className={token?"app-shell":"workspace"}>{token?<><aside className="app-sidebar"><span className="sectiontag">OPERATOR CONSOLE</span><a href="#admin-overview">Overview</a><a href="#admin-analytics">Analytics & DNS queue</a><a href="#admin-users">Users</a><a href="#admin-domains">Domains</a><a href="#admin-moderation">Abuse & audit log</a></aside><div className="workspace" id="admin-overview"><Admin token={token}/></div></>:<><div className="sectiontag">RESTRICTED ACCESS</div><h2>Administrator sign in</h2><form className="accountpanel" onSubmit={login}><label htmlFor="admin-email">Username or email</label><input id="admin-email" type="text" autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="Username or full email" maxLength={254} required value={email} onChange={e=>setEmail(e.target.value)}/><label htmlFor="admin-password">Password</label><input id="admin-password" type="password" autoComplete="current-password" required minLength={12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/><button disabled={busy}>{busy?'Signing in…':'Sign in'}</button></form><p role="alert">{error}</p></>}</main></>;
}
