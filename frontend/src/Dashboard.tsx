import {useState, useEffect, type FormEvent} from 'react';

import DnsRecords from './DnsRecords';
import DnsHealth from './DnsHealth';
import WorkspaceAnalytics from './WorkspaceAnalytics';
import Billing from './Billing';
import {ReportAbuse} from './Abuse';

type Domain = {id:number;name:string;status:string;dns_active:boolean;created_at?:string|null};
type Account = {id:number;email:string;is_admin:boolean};
type Preview = {rrset:{name:string;type:string;ttl:number;records:{content:string}[]};applied:boolean};
async function api<T>(path:string, token?:string, method='GET', body?:unknown):Promise<T>{
 const response=await fetch('/api/v1'+path,{method,headers:{...(token?{Authorization:'Bearer '+token}:{}),...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});
 if(!response.ok){const payload=await response.json().catch(()=>null);throw new Error(response.status===401?'Invalid credentials or session expired. Sign in again.':typeof payload?.detail==='string'?payload.detail:'Request failed ('+response.status+').');}
 return response.status===204?undefined as T:await response.json() as T;
}
export default function Dashboard(){
 const [token,setToken]=useState('');
 const [account,setAccount]=useState<Account|null>(null);
 const [domains,setDomains]=useState<Domain[]>([]);
 const [mode,setMode]=useState<'login'|'register'>(window.location.pathname==='/register'?'register':'login');
 const [email,setEmail]=useState('');
 const [password,setPassword]=useState('');
 const [name,setName]=useState(()=>{const v=new URLSearchParams(window.location.search).get('name')||'';return /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(v)?v:'';});
 const [showPassword,setShowPassword]=useState(false);
 function route(path:string){window.history.replaceState(null,'',path+(path!=='/dashboard'&&name?'?'+new URLSearchParams({name}):''));}
 function switchMode(next:'login'|'register'){setMode(next);setMessage('');setPassword('');setShowPassword(false);route(next==='login'?'/login':'/register');}
 useEffect(()=>{const listener=(e:Event)=>{const value=(e as CustomEvent<string>).detail;if(/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(value))setName(value);};window.addEventListener('nexora:reserve',listener);return()=>window.removeEventListener('nexora:reserve',listener);},[]);
 const [domainSearch,setDomainSearch]=useState(''),[sort,setSort]=useState('newest');
 const filtered=domains.filter(d=>d.name.includes(domainSearch.trim().toLowerCase())).sort((a,b)=>sort==='name'?a.name.localeCompare(b.name):b.id-a.id);
 const [selected,setSelected]=useState<number|null>(null);
 const [kind,setKind]=useState('CNAME');
 const [value,setValue]=useState('');
 const [ttl,setTtl]=useState(300);
 const [preview,setPreview]=useState<Preview|null>(null);
 const [message,setMessage]=useState('');
 const [busy,setBusy]=useState(false);
 const [currentPassword,setCurrentPassword]=useState(''),[newPassword,setNewPassword]=useState('');
 function logout(){window.history.replaceState(null,'','/login');setMode('login');setToken('');setAccount(null);setDomains([]);setSelected(null);setPreview(null);setPassword('');setCurrentPassword('');setNewPassword('');setMessage('');}
 useEffect(()=>{if(!token)return;const timer=window.setTimeout(logout,30*60*1000);return()=>window.clearTimeout(timer);},[token]);
 async function action(fn:()=>Promise<void>){setBusy(true);setMessage('');try{await fn();}catch(e){setMessage(e instanceof Error?e.message:'Request failed.');}finally{setBusy(false);}}
 async function authenticate(e:FormEvent){e.preventDefault();await action(async()=>{
  const result=await api<{access_token:string}>('/auth/'+mode,undefined,'POST',{email,password});
  const user=await api<Account>('/auth/me',result.access_token);
  const list=await api<Domain[]>('/domains',result.access_token);
  setToken(result.access_token);setAccount(user);setDomains(list);setPassword('');setShowPassword(false);route('/dashboard');
 });}
 async function changePassword(e:FormEvent){e.preventDefault();await action(async()=>{const result=await api<{access_token:string}>('/auth/change-password',token,'POST',{current_password:currentPassword,new_password:newPassword});setToken(result.access_token);setCurrentPassword('');setNewPassword('');setMessage('Password changed. Previous sessions are no longer valid.');});}
 async function claim(e:FormEvent){e.preventDefault();await action(async()=>{
  const domain=await api<Domain>('/domains',token,'POST',{name});
  setDomains(old=>[...old,domain]);setName('');setMessage('Name reserved in the local registry. DNS is not active.');
 });}
 async function release(domain:Domain){if(!window.confirm('Release '+domain.name+' from your account?'))return;await action(async()=>{
  await api('/domains/'+domain.id,token,'DELETE');setDomains(old=>old.filter(d=>d.id!==domain.id));if(selected===domain.id){setSelected(null);setPreview(null);}setMessage('Reservation released.');
 });}
 async function dns(e:FormEvent){e.preventDefault();if(selected===null)return;setPreview(null);await action(async()=>{
  setPreview(await api<Preview>('/domains/'+selected+'/dns/preview',token,'POST',{type:kind,value,ttl}));
 });}
 return <div className={account?'app-shell':'auth-shell'}>{account&&<aside className="app-sidebar"><a href="/" className="brand"><img className="brandicon" src="/nexora.svg" alt=""/> nexora.</a><a href="#workspace">Overview</a><a href="#reservations">My domains</a><a href="#analytics">Analytics</a><a href="#billing">Billing</a><a href="#notifications">Alerts</a><a href="#security">Settings</a><a href="#support">Help and support</a>{account.is_admin&&<a href="/admin">Admin console ↗</a>}</aside>}<section className="workspace" id="workspace"><div className="sectiontag">YOUR WORKSPACE</div><h2>{account?'Manage your domains':'Start your account'}</h2>
 <p className="muted">Development preview. Reservations are local; DNS changes are not published.</p>
 {!account?<div className="accountpanel"><div className="tabs"><button type="button" disabled={busy} aria-pressed={mode==='login'} onClick={()=>switchMode('login')}>Sign in</button><button type="button" disabled={busy} aria-pressed={mode==='register'} onClick={()=>switchMode('register')}>Create account</button></div>
 <form onSubmit={authenticate}><label htmlFor="account-email">Email</label><input id="account-email" type="email" required autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)}/><label htmlFor="account-password">Password (12–128 characters)</label><input id="account-password" type={showPassword?"text":"password"} required minLength={12} maxLength={128} autoComplete={mode==='login'?'current-password':'new-password'} value={password} onChange={e=>setPassword(e.target.value)}/><button type="button" className="themebutton" onClick={()=>setShowPassword(v=>!v)}>{showPassword?"Hide password":"Show password"}</button>{mode==="register"&&<p className="muted">{password.length<12?"Use at least 12 characters.": "Minimum length met; use a unique password."}</p>}<button disabled={busy}>{busy?'Working…':mode==='login'?'Sign in':'Create account'}</button></form></div>:<>
 <div className="accountbar"><div><strong>{account.email}</strong><p className="muted">Signed in · session stored in memory</p></div><button disabled={busy} onClick={logout}>Sign out</button></div>
 <div className="metrics"><article><span className="muted">Reserved domains</span><h3>{domains.length}</h3></article><article><span className="muted">Live DNS</span><h3>{domains.filter(d=>d.dns_active).length}</h3></article><article><span className="muted">Available reservation quota</span><h3>{Math.max(0,5-domains.length)}</h3></article></div>
 <form className="accountpanel" onSubmit={claim}><label htmlFor="claim-name">Reserve a name</label><input id="claim-name" required maxLength={63} value={name} onChange={e=>setName(e.target.value)} placeholder="my-portfolio"/><button disabled={busy}>Reserve name</button></form>
 <div className="domainlist" id="reservations"><h3>Your reservations</h3><div className="registrytools"><label>Search domains<input value={domainSearch} onChange={e=>setDomainSearch(e.target.value)} placeholder="Search reserved names"/></label><label>Sort by<select value={sort} onChange={e=>setSort(e.target.value)}><option value="newest">Newest first</option><option value="name">Name A–Z</option></select></label></div><div className="tablewrap"><table><thead><tr><th>Name</th><th>Reserved at</th><th>DNS status</th><th>Actions</th></tr></thead><tbody>{filtered.length===0?<tr><td colSpan={4}>{domains.length?"No matching reservations.":"No reservations yet."}</td></tr>:filtered.map(d=><tr className="domainrow" key={d.id}><td><strong>{d.name}</strong></td><td>{d.created_at?new Date(d.created_at).toLocaleString():"Not available"}</td><td>{d.dns_active?"Active":"Inactive · reserved"}</td><td><div className="domainactions"><button disabled={busy} onClick={()=>{setSelected(d.id);setPreview(null);setValue('');}}>Manage DNS</button><button className="danger" disabled={busy} onClick={()=>release(d)}>Release</button></div></td></tr>)}</tbody></table></div></div>
 {selected!==null&&<form className="accountpanel" onSubmit={dns}><h3>DNS preview — {domains.find(d=>d.id===selected)?.name}</h3><label htmlFor="record-type">Record type</label><select id="record-type" value={kind} onChange={e=>{setKind(e.target.value);setPreview(null);}}>{['A','AAAA','CNAME','TXT'].map(t=><option key={t}>{t}</option>)}</select><label htmlFor="record-value">Record value</label><input id="record-value" required maxLength={253} value={value} onChange={e=>{setValue(e.target.value);setPreview(null);}}/><label htmlFor="record-ttl">TTL (seconds)</label><input id="record-ttl" type="number" required min={60} max={86400} value={ttl} onChange={e=>{setTtl(Number(e.target.value));setPreview(null);}}/><button disabled={busy}>Validate record</button>{preview&&<div role="status" className="previewresult"><strong>Preview only — not published</strong><p>{preview.rrset.name} · {preview.rrset.type} · TTL {preview.rrset.ttl}</p><p>{preview.rrset.records.map(r=>r.content).join(', ')}</p></div>}</form>}
 {selected!==null&&<><DnsRecords key={selected} token={token} domainId={selected}/><DnsHealth key={selected} token={token} domainId={selected}/></>}
 <WorkspaceAnalytics token={token} domainCount={domains.length}/><Billing token={token} domainCount={domains.length}/><details className="accountpanel" id="security"><summary>Account security</summary><form onSubmit={changePassword}><label htmlFor="current-password">Current password</label><input id="current-password" type="password" autoComplete="current-password" minLength={12} maxLength={128} required value={currentPassword} onChange={e=>setCurrentPassword(e.target.value)}/><label htmlFor="new-password">New password</label><input id="new-password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={newPassword} onChange={e=>setNewPassword(e.target.value)}/><button disabled={busy}>Change password</button></form></details>
 <div id="support"><ReportAbuse token={token}/></div>
 {account.is_admin&&<p><a className="navcta" href="/admin">Open dedicated admin console ↗</a></p>}
 </>}
 <p role="status" className="feedback">{message}</p></section></div>;
}
