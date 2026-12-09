import {useEffect,useState} from 'react';
import {Moderation} from './Abuse';
type Stats={users:number;domains:number;live_dns:number};
type User={id:number;email:string;is_admin:boolean};
type Domain={id:number;name:string;owner_id:number;owner_email:string;created_at:string;dns_active:boolean};
export default function Admin({token}:{token:string}){
 const [stats,setStats]=useState<Stats|null>(null);
 const [users,setUsers]=useState<User[]>([]);
 const [domains,setDomains]=useState<Domain[]>([]);
 const [search,setSearch]=useState(''),[queryText,setQueryText]=useState('');
 const [page,setPage]=useState(0);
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
  const query='?offset='+page*25+'&limit=26&q='+encodeURIComponent(queryText);
  Promise.all([get<Stats>('stats'),get<User[]>('users'+query),get<Domain[]>('domains'+query)]).then(([s,u,d])=>{if(!controller.signal.aborted){setStats(s);setUsers(u);setDomains(d);}}).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Request failed.');}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return()=>controller.abort();
 },[token,page,revision,queryText]);
 function exportCsv(){
  const safe=(v:unknown)=>{let s=String(v??'');if(/^[\s]*[=+@\-]/.test(s)||/^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"';};
  const csv=[['Name','Owner ID','Owner email','Reservation date','DNS'],...domains.slice(0,25).map(d=>[d.name,d.owner_id,d.owner_email,d.created_at,d.dns_active?'Active':'Inactive'])].map(r=>r.map(safe).join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='domainflow-domains-page-'+(page+1)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 return <section className="adminpanel"><div className="sectiontag">OPERATOR CONSOLE</div><h2>Platform administration</h2><p className="muted">Registry overview and abuse report review. DNS suspension is not enabled.</p><button disabled={loading} onClick={()=>setRevision(v=>v+1)}>Refresh</button>
 {loading&&<p role="status">Loading registry…</p>}{error&&<p role="alert" className="error">{error}</p>}
 {stats&&<><div className="metrics adminmetrics">{[['Registered users',stats.users],['Reserved domains',stats.domains],['Live DNS',stats.live_dns]].map(([label,count])=><article key={label}><span className="muted">{label}</span><h3>{count}</h3></article>)}</div>
 <form className="accountpanel" onSubmit={e=>{e.preventDefault();setPage(0);setQueryText(search);}}><label htmlFor="registry-search">Search users or domains</label><input id="registry-search" maxLength={254} value={search} onChange={e=>setSearch(e.target.value)} placeholder="Email or domain name"/><button disabled={loading}>Search</button><button type="button" onClick={()=>{setSearch('');setQueryText('');setPage(0);}}>Clear</button></form>
 <h3>Registered users</h3><div className="tablewrap"><table><thead><tr><th>ID</th><th>Email</th><th>Role</th></tr></thead><tbody>{users.slice(0,25).map(u=><tr key={u.id}><td>{u.id}</td><td>{u.email}</td><td>{u.is_admin?'Administrator':'User'}</td></tr>)}</tbody></table></div>{users.length===0&&<p>No users on this page.</p>}
 <h3>Domain registry</h3><button disabled={loading||!domains.length} onClick={exportCsv}>Export current domain page CSV</button><div className="tablewrap"><table><thead><tr><th>Name</th><th>Owner ID</th><th>Owner email</th><th>Reserved at</th><th>DNS</th></tr></thead><tbody>{domains.slice(0,25).map(d=><tr key={d.id}><td>{d.name}</td><td>{d.owner_id}</td><td>{d.owner_email}</td><td>{new Date(d.created_at).toLocaleString()}</td><td>{d.dns_active?'Active':'Inactive'}</td></tr>)}</tbody></table></div>{domains.length===0&&<p>No domains on this page.</p>}
 <div className="domainactions"><button disabled={loading||page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1}</span><button disabled={loading||(users.length<=25&&domains.length<=25)} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}
 <Moderation token={token}/>
 </section>;
}
