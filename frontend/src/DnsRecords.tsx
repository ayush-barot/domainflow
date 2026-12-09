import {useState,useEffect,type FormEvent} from 'react';
import {request,errorText} from './managementApi';
type RecordRow={type:string;value:string;ttl:number;status:string;deleted:boolean};
export default function DnsRecords({token,domainId}:{token:string;domainId:number}){
 const path='/domains/'+domainId+'/dns/records';
 const [rows,setRows]=useState<RecordRow[]>([]);
 const [kind,setKind]=useState('A'),[value,setValue]=useState(''),[ttl,setTtl]=useState(300);
 const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[message,setMessage]=useState(''),[revision,setRevision]=useState(0);
 useEffect(()=>{const c=new AbortController();setLoading(true);
 request<RecordRow[]>(token,path,'GET',undefined,c.signal).then(r=>{if(!c.signal.aborted)setRows(r);}).catch(e=>{if(!c.signal.aborted)setMessage(errorText(e));}).finally(()=>{if(!c.signal.aborted)setLoading(false);});return()=>c.abort();},[token,path,revision]);
 async function save(e:FormEvent){e.preventDefault();setBusy(true);setMessage('');try{await request(token,path,'PUT',{type:kind,value,ttl});setMessage('Desired record saved. Publication requires operator synchronization.');setRevision(v=>v+1);}catch(e){setMessage(errorText(e));}finally{setBusy(false);}}
 async function remove(row:RecordRow){if(!window.confirm('Request deletion of '+row.type+' record?'))return;setBusy(true);setMessage('');try{await request(token,path+'/'+row.type,'DELETE');setMessage('Deletion requested; awaiting synchronization.');setRevision(v=>v+1);}catch(e){setMessage(errorText(e));}finally{setBusy(false);}}
 return <section className="management"><h3>Saved DNS records</h3><p className="muted">One value per type. Saving does not publish DNS. CNAME cannot coexist with other record types.</p><button disabled={busy||loading} onClick={()=>setRevision(v=>v+1)}>Refresh records</button>
 {loading?<p role="status">Loading records…</p>:<div className="recordgrid">{rows.length===0?<p>No saved records.</p>:rows.map(r=><article key={r.type}><strong>{r.type}</strong><p className="recordvalue">{r.value}</p><p className="muted">TTL {r.ttl} · {r.deleted?'Deletion pending':r.status==='pending'?'Pending sync':'Accepted by DNS server'}</p><div className="domainactions"><button disabled={busy||loading} onClick={()=>{setKind(r.type);setValue(r.value);setTtl(r.ttl);}}>Edit / restore</button><button disabled={busy||loading||r.deleted} onClick={()=>remove(r)}>Delete</button></div></article>)}</div>}
 <form className="accountpanel" onSubmit={save}><h3>Add or replace record</h3><label htmlFor="save-kind">Type</label><select id="save-kind" value={kind} onChange={e=>setKind(e.target.value)}>{['A','AAAA','CNAME','TXT'].map(t=><option key={t}>{t}</option>)}</select><label htmlFor="save-value">Value</label><input id="save-value" required maxLength={253} value={value} onChange={e=>setValue(e.target.value)}/><label htmlFor="save-ttl">TTL (seconds)</label><input id="save-ttl" type="number" min={60} max={86400} required value={ttl} onChange={e=>setTtl(Number(e.target.value))}/><button disabled={busy||loading}>Save desired record</button></form><p role="status">{message}</p></section>;
}
