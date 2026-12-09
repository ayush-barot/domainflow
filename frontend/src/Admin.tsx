import {useEffect,useState} from 'react';
import {Moderation} from './Abuse';
type Stats={users:number;domains:number;live_dns:number};
type User={id:number;email:string;is_admin:boolean};
type Domain={id:number;name:string;owner_id:number;dns_active:boolean};
export default function Admin({token}:{token:string}){
 const [stats,setStats]=useState<Stats|null>(null);
 const [users,setUsers]=useState<User[]>([]);
 const [domains,setDomains]=useState<Domain[]>([]);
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
  const query='?offset='+page*25+'&limit=25';
  Promise.all([get<Stats>('stats'),get<User[]>('users'+query),get<Domain[]>('domains'+query)]).then(([s,u,d])=>{if(!controller.signal.aborted){setStats(s);setUsers(u);setDomains(d);}}).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Request failed.');}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return()=>controller.abort();
 },[token,page,revision]);
 return <section className="adminpanel"><div className="sectiontag">OPERATOR CONSOLE</div><h2>Platform administration</h2><p className="muted">Registry overview and abuse report review. DNS suspension is not enabled.</p><button disabled={loading} onClick={()=>setRevision(v=>v+1)}>Refresh</button>
 {loading&&<p role="status">Loading registry…</p>}{error&&<p role="alert" className="error">{error}</p>}
 {stats&&<><div className="metrics adminmetrics">{[['Registered users',stats.users],['Reserved domains',stats.domains],['Live DNS',stats.live_dns]].map(([label,count])=><article key={label}><span className="muted">{label}</span><h3>{count}</h3></article>)}</div>
 <h3>Registered users</h3><div className="tablewrap"><table><thead><tr><th>ID</th><th>Email</th><th>Role</th></tr></thead><tbody>{users.map(u=><tr key={u.id}><td>{u.id}</td><td>{u.email}</td><td>{u.is_admin?'Administrator':'User'}</td></tr>)}</tbody></table></div>{users.length===0&&<p>No users on this page.</p>}
 <h3>Domain registry</h3><div className="tablewrap"><table><thead><tr><th>Name</th><th>Owner ID</th><th>DNS</th></tr></thead><tbody>{domains.map(d=><tr key={d.id}><td>{d.name}</td><td>{d.owner_id}</td><td>{d.dns_active?'Active':'Inactive'}</td></tr>)}</tbody></table></div>{domains.length===0&&<p>No domains on this page.</p>}
 <div className="domainactions"><button disabled={loading||page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1}</span><button disabled={loading||(page+1)*25>=Math.max(stats.users,stats.domains)} onClick={()=>setPage(p=>p+1)}>Next</button></div></>}
 <Moderation token={token}/>
 </section>;
}
