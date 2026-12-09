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
 if(!user.is_admin)throw new Error('Administrator access required.');
 setToken(result.access_token);
 }catch(e){setError(errorText(e));}finally{setPassword('');setBusy(false);}}
 return <><header><a className="brand" href="/">◈ DomainFlow</a><a href="/#workspace">User workspace</a>{token&&<button onClick={()=>setToken('')}>Sign out</button>}</header><main className="workspace">{token?<Admin token={token}/>:<><div className="sectiontag">RESTRICTED ACCESS</div><h2>Administrator sign in</h2><form className="accountpanel" onSubmit={login}><label htmlFor="admin-email">Username or email</label><input id="admin-email" type="text" autoComplete="username" autoCapitalize="none" spellCheck={false} placeholder="Username or full email" maxLength={254} required value={email} onChange={e=>setEmail(e.target.value)}/><p className="muted">For Gmail accounts, enter just the username. Other accounts use the full email.</p><label htmlFor="admin-password">Password</label><input id="admin-password" type="password" autoComplete="current-password" required minLength={12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/><button disabled={busy}>{busy?'Signing in…':'Sign in'}</button></form><p role="alert">{error}</p></>}</main></>;
}
