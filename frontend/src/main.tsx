/// <reference types="vite/client" />
import React, {useState, type FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import Dashboard from './Dashboard';
import AdminPage from './AdminPage';

const staticDemo = import.meta.env.VITE_STATIC_DEMO === 'true';
const features = [
 ['01','Find your name','Validate a DNS-compatible name before registering.'],
 ['02','Connect your site','Planned: point your subdomain to an existing website.'],
 ['03','Control your DNS','Save and edit DNS settings in your dashboard. Public DNS activation is pending.']
];
function App(){
 const [name,setName]=useState('');
 const [message,setMessage]=useState('');
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState(false);
 async function search(e:FormEvent){
  e.preventDefault(); setBusy(true); setError(false); setMessage('');
  if(staticDemo){
   const label=name.trim().toLowerCase();
   const valid=/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label);
   setError(!valid);
   setMessage(valid?label+' is a valid DNS label. Live availability is not checked in this demo.':'Use 1–63 letters, digits or hyphens, with no leading or trailing hyphen.');
   setBusy(false);return;
  }
  try{
   const res=await fetch('/api/v1/domains/availability?'+new URLSearchParams({name}));
   if(!res.ok){setError(true);setMessage(res.status===422?'Use 1–63 letters, digits or hyphens, with no leading or trailing hyphen.':'Validation failed. Please try again.');return;}
   const result=await res.json();
   setError(!result.available);
   setMessage(result.available?result.name+' is available in the local registry. Sign in to reserve it.':'This name is reserved or taken.');
  }catch{setError(true);setMessage('Cannot reach the validation service. Please try again later.');}
  finally{setBusy(false);}
 }
 return <><header><a className="brand" href="#home"><img className="brandicon" src="/nexora.svg" alt=""/> nexora<span className="dot">.</span></a><nav><a href="#features">Features</a><a href="#roadmap">Roadmap</a></nav><a className="navcta" href="#workspace">Workspace ↗</a></header>
 <main id="home"><section className="hero"><div className="eyebrow"><span/> {staticDemo?'HOSTED FRONTEND DEMO':'BUILD BEYOND BOUNDARIES · PREVIEW'}</div><h1>Your digital identity.<br/><em>Starts here.</em></h1><p className="intro">Discover your name, connect your website, and take control of your DNS — all in one powerful platform.</p>
 <form id="search" onSubmit={search}><label htmlFor="domain">Find your name</label><div className="searchbox"><span className="globe" aria-hidden="true">◎</span><input id="domain" placeholder="your-name" value={name} onChange={e=>{setName(e.target.value);setMessage('');}} required disabled={busy}/><button disabled={busy}>{busy?'Checking…':staticDemo?'Validate name ↗':'Check availability ↗'}</button></div><p className={error?'feedback error':'feedback'} role="status">{message||'Preview mode · No domains are registered or reserved by this search.'}</p></form>
 <p className="muted">Internal name registry · Public DNS activation pending</p><div className="trust"><span>✓ Free subdomain goal</span><span>✓ Self-hosted architecture</span><span>✓ No hosting lock-in</span></div></section>
 <section className="features" id="features"><div className="sectiontag">THE PLATFORM</div><h2>Everything starts with a name.</h2><div className="cards">{features.map(([n,t,d])=><article key={n}><span className="num">{n}</span><h3>{t}</h3><p>{d}</p></article>)}</div></section>
 <section className="roadmap" id="roadmap"><div><div className="sectiontag">BUILDING IN PUBLIC</div><h2>Independent by design.</h2><p>Nexora offers account access, internal name reservations and saved DNS settings. The hosted portal uses HTTPS; public subdomain delegation and DNS publishing are not active.</p></div><a href="https://github.com/ayush-barot/domainflow">Explore the source ↗</a></section>{staticDemo?<section className="workspace" id="workspace"><div className="sectiontag">HOSTED DEMO</div><h2>Explore the workspace</h2><p className="muted">This hosted frontend demonstrates the interface and DNS label validation. Account registration, database operations and public DNS are not connected. Do not enter credentials here.</p><div className="cards">{[['User dashboard','workspace.png'],['DNS manager','dns-manager.png'],['Admin dashboard','admin.png']].map(([title,file])=><article key={file}><h3>{title}</h3><a href={'https://github.com/ayush-barot/domainflow/blob/main/docs/screenshots/'+file}>View tested interface ↗</a></article>)}</div></section>:<Dashboard/>}</main><footer><span>nexora.</span><span>Development preview · No live DNS provisioning</span></footer></>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode>{!staticDemo && /^\/admin\/?$/.test(window.location.pathname)?<AdminPage/>:<App/>}</React.StrictMode>);
