import {useEffect,useState} from 'react';
import {Moderation} from './Abuse';
type Analytics={reservations:{date:string;count:number}[];pending_records:number;pending_deletions:number;open_reports:number};
type Stats={users:number;domains:number;live_dns:number};
type User={id:number;email:string;is_admin:boolean};
type Domain={id:number;name:string;owner_id:number;owner_email:string;created_at:string;dns_active:boolean};
export default function Admin({token}:{token:string}){
 const [stats,setStats]=useState<Stats|null>(null);
 const [users,setUsers]=useState<User[]>([]);
 const [domains,setDomains]=useState<Domain[]>([]);
 const [search,setSearch]=useState(''),[queryText,setQueryText]=useState('');
 const [userPage,setUserPage]=useState(0),[domainPage,setDomainPage]=useState(0);
 const [days,setDays]=useState(30),[analytics,setAnalytics]=useState<Analytics|null>(null),[exporting,setExporting]=useState(false);
 const [revision,setRevision]=useState(0);
 const [error,setError]=useState('');
 const [loading,setLoading]=useState(true);
 useEffect(()=>{
  const controller=new AbortController();
  async function get<T>(path:string):Promise<T>{
   const r=await fetch('/api/v1/admin/'+path,{headers:{Authorization:'Bearer '+token},signal:controller.signal});
   if(!r.ok)throw new Error(r.status===403?'Administrator access required.':r.status===401?'Session expired. Sign in again.':'Unable to load admin data.');
   return r.json() as Promise<T>;
  }
  setLoading(true);setError('');setStats(null);setUsers([]);setDomains([]);
  const query=(page:number)=>'?offset='+page*25+'&limit=26&q='+encodeURIComponent(queryText);
  Promise.all([get<Stats>('stats'),get<User[]>('users'+query(userPage)),get<Domain[]>('domains'+query(domainPage))]).then(([s,u,d])=>{if(!controller.signal.aborted){setStats(s);setUsers(u);setDomains(d);}}).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Request failed.');}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return()=>controller.abort();
 },[token,userPage,domainPage,revision,queryText]);
 useEffect(()=>{const c=new AbortController();setAnalytics(null);fetch('/api/v1/admin/analytics?days='+days,{headers:{Authorization:'Bearer '+token},signal:c.signal}).then(async r=>{if(!r.ok)throw Error('Analytics unavailable');return r.json() as Promise<Analytics>;}).then(a=>{if(!c.signal.aborted)setAnalytics(a);}).catch(()=>{});return()=>c.abort();},[token,days,revision]);
 async function exportCsv(registry:'users'|'domains'){setExporting(true);setError('');try{const r=await fetch('/api/v1/admin/export/'+registry,{headers:{Authorization:'Bearer '+token},cache:'no-store'});if(!r.ok)throw Error('Export failed.');const url=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=url;a.download='nexora-'+registry+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){setError(e instanceof Error?e.message:'Export failed.');}finally{setExporting(false);}}
 function pagination(page:number,setPage:(n:number)=>void,length:number){return <div className="domainactions"><button disabled={loading||page===0} onClick={()=>setPage(page-1)}>Previous</button><span>Page {page+1}</span><button disabled={loading||length<=25} onClick={()=>setPage(page+1)}>Next</button></div>;}

 return <section className="adminpanel"><div className="sectiontag">OPERATOR CONSOLE</div><h2>Platform administration</h2><p className="muted">Registry overview and abuse report review. DNS suspension is not enabled.</p><button disabled={loading} onClick={()=>setRevision(v=>v+1)}>Refresh</button>
 {loading&&<p role="status">Loading registry…</p>}{error&&<p role="alert" className="error">{error}</p>}
 {stats&&<><div className="metrics adminmetrics">{[['Registered users',stats.users],['Reserved domains',stats.domains],['Live DNS',stats.live_dns]].map(([label,count])=><article key={label}><span className="muted">{label}</span><h3>{count}</h3></article>)}</div>
 <section id="admin-analytics"><h3>Registry analytics</h3><label>Period <select value={days} onChange={e=>setDays(Number(e.target.value))}>{[7,30,90].map(n=><option key={n} value={n}>Last {n} days</option>)}</select></label><p className="muted">Currently reserved names by creation date (UTC). Released names are excluded; historical signup dates are unavailable.</p>{analytics?<><div className="metrics adminmetrics">{[['Pending records',analytics.pending_records],['Pending deletions',analytics.pending_deletions],['Open reports',analytics.open_reports]].map(([label,n])=><article key={label}><span>{label}</span><h3>{n}</h3></article>)}</div><div className="tablewrap"><table><thead><tr><th>Date (UTC)</th><th>Reservations</th><th>Relative count</th></tr></thead><tbody>{analytics.reservations.map(d=><tr key={d.date}><td>{d.date}</td><td>{d.count}</td><td><meter min={0} max={Math.max(1,...analytics.reservations.map(v=>v.count))} value={d.count}/></td></tr>)}</tbody></table></div></>:<p>Analytics loading or unavailable.</p>}</section><form className="accountpanel" onSubmit={e=>{e.preventDefault();setUserPage(0);setDomainPage(0);setQueryText(search);}}><label htmlFor="registry-search">Search users or domains</label><input id="registry-search" maxLength={254} value={search} onChange={e=>setSearch(e.target.value)} placeholder="Email or domain name"/><button disabled={loading}>Search</button><button type="button" onClick={()=>{setSearch('');setQueryText('');setUserPage(0);setDomainPage(0);}}>Clear</button></form>
 <h3 id="admin-users">Registered users</h3><button disabled={exporting} onClick={()=>void exportCsv("users")}>Export all users CSV</button><div className="tablewrap"><table><thead><tr><th>ID</th><th>Email</th><th>Role</th></tr></thead><tbody>{users.slice(0,25).map(u=><tr key={u.id}><td>{u.id}</td><td>{u.email}</td><td>{u.is_admin?'Administrator':'User'}</td></tr>)}</tbody></table></div>{users.length===0&&<p>No users on this page.</p>}
 {pagination(userPage,setUserPage,users.length)}<h3 id="admin-domains">Domain registry</h3><button disabled={exporting} onClick={()=>void exportCsv("domains")}>Export all domains CSV</button><div className="tablewrap"><table><thead><tr><th>Name</th><th>Owner ID</th><th>Owner email</th><th>Reserved at</th><th>DNS</th></tr></thead><tbody>{domains.slice(0,25).map(d=><tr key={d.id}><td>{d.name}</td><td>{d.owner_id}</td><td>{d.owner_email}</td><td>{new Date(d.created_at).toLocaleString()}</td><td>{d.dns_active?'Active':'Inactive'}</td></tr>)}</tbody></table></div>{domains.length===0&&<p>No domains on this page.</p>}
 {pagination(domainPage,setDomainPage,domains.length)}</>}
 <div id="admin-moderation"><Moderation token={token}/></div>
 </section>;
}
