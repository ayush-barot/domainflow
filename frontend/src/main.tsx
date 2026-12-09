/// <reference types="vite/client" />
import React, {useState, useEffect, useRef, type FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import Dashboard from './Dashboard';
import AdminPage from './AdminPage';
import NameGenerator from './NameGenerator';
import HostingGuides from './HostingGuides';
import Pricing from './Pricing';

const staticDemo = import.meta.env.VITE_STATIC_DEMO === 'true';
const features = [
 ['01','Instant name search','Check actual availability in the internal registry.'],
 ['02','Domain reservations','Reserve a unique name and manage ownership.'],
 ['03','DNS management','Save A, AAAA, CNAME and TXT configurations.'],
 ['04','Secure accounts','Argon2 passwords, expiring JWT sessions and ownership checks.'],
 ['05','Independent infrastructure','Self-host with Docker and PostgreSQL.'],
 ['06','Operator console','Review reservations, abuse reports and audit events.']
];
function App(){
 const [name,setName]=useState('');
 const [message,setMessage]=useState('');
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState(false);
 const [available,setAvailable]=useState('');
 const [recent,setRecent]=useState<string[]>([]);
 const [menu,setMenu]=useState(false);
 const [light,setLight]=useState(false);
 const [suggestions,setSuggestions]=useState<string[]>([]);
 const active=useRef<AbortController|null>(null);
 const label=name.trim().toLowerCase();
 const valid=/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label);
 useEffect(()=>{document.documentElement.dataset.theme=light?'light':'dark';return()=>{delete document.documentElement.dataset.theme;};},[light]);
 useEffect(()=>{if(!valid)return;const timer=setTimeout(()=>void check(label),500);return()=>{clearTimeout(timer);active.current?.abort();};},[label,valid]);
 function changeName(value:string){active.current?.abort();setName(value);setBusy(false);setAvailable('');setSuggestions([]);setMessage('');setError(false);}
 async function check(value:string){
  active.current?.abort();const controller=new AbortController();active.current=controller;
  setAvailable('');setSuggestions([]);setError(false);
  if(!/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(value)){setError(true);setMessage('Use 1–63 letters, digits or hyphens, with no leading or trailing hyphen.');setBusy(false);return;}
  if(staticDemo){setMessage(value+' is a valid DNS label. Live availability is not checked in this demo.');setBusy(false);return;}
  setBusy(true);setMessage('');
  const timer=setTimeout(()=>controller.abort(),12000);
  try{
   const res=await fetch('/api/v1/domains/availability?'+new URLSearchParams({name:value}),{signal:controller.signal});
   if(!res.ok)throw new Error('Availability check failed.');
   const result=await res.json();
   if(active.current!==controller||controller.signal.aborted)return;
   setRecent(old=>[value,...old.filter(v=>v!==value)].slice(0,5));
   setError(!result.available);
   setAvailable(result.available?result.name:'');
   setMessage(result.available?result.name+' is available in the local registry. Sign in to reserve it.':'This name is reserved or taken.');
   if(!result.available)setSuggestions([value+'-studio','get-'+value,value+'-dev'].filter(v=>v.length<=63));
  }catch{if(active.current===controller){setError(true);setMessage(controller.signal.aborted?'Check cancelled or timed out. Try again.':'Cannot reach the validation service. Please try again later.');}}
  finally{clearTimeout(timer);if(active.current===controller)setBusy(false);}
 }
 function search(e:FormEvent){e.preventDefault();void check(label);}
 function reserve(){if(!available||available!==label)return;window.location.assign('/login?'+new URLSearchParams({name:available}));}
 return <><header><a className="brand" href="#home"><img className="brandicon" src="/nexora.svg" alt=""/> nexora<span className="dot">.</span></a><button className="mobilemenu" aria-expanded={menu} aria-controls="product-nav" onClick={()=>setMenu(v=>!v)}>Menu</button><nav id="product-nav" className={menu?'navopen':''} onClick={()=>setMenu(false)}><a href="#features">Product</a><a href="#search">Domains</a><a href="#workflow">DNS Management</a>{!staticDemo&&<a href="#name-generator">Name generator</a>}<a href="https://github.com/ayush-barot/domainflow#readme">Documentation</a></nav><div className="navtools"><button className="themebutton" aria-label="Toggle color theme" onClick={()=>setLight(v=>!v)}>{light?'Dark':'Light'}</button>{!staticDemo&&<><a className="navcta" href="/login">Sign in ↗</a><a className="navcta" href="/register">Get started</a></>}</div></header>
 <main id="home"><section className="hero"><div className="eyebrow"><span/> {staticDemo?'HOSTED FRONTEND DEMO':'BUILD BEYOND BOUNDARIES · PREVIEW'}</div><h1>Your digital identity.<br/><em>Starts here.</em></h1><p className="intro">Discover your name, connect your website, and take control of your DNS — all in one powerful platform.</p>
 <form id="search" onSubmit={search}><label htmlFor="domain">Find your name</label><div className="searchbox"><span className="globe" aria-hidden="true">⌕</span><input id="domain" placeholder="your-name" value={name} onChange={e=>changeName(e.target.value)} maxLength={63} required/><button disabled={!valid||busy}>{busy?'Checking…':staticDemo?'Validate name ↗':'Check availability ↗'}</button></div><p className={error?'feedback error':'feedback'} role="status">{message||'Preview mode · No domains are registered or reserved by this search.'}</p>{name&&!valid&&<p className="error">Enter a valid DNS label.</p>}{available===label&&available&&<div className="searchresult"><strong>{available}</strong><span>Available internally</span><button type="button" onClick={reserve}>Reserve name</button></div>}{suggestions.length>0&&<div className="searchchips"><span>Try another name (unchecked): </span>{suggestions.map(v=><button type="button" key={v} onClick={()=>changeName(v)}>{v}</button>)}</div>}{recent.length>0&&<div className="searchchips"><span>Recent: </span>{recent.map(v=><button type="button" key={v} onClick={()=>changeName(v)}>{v}</button>)}</div>}</form>
 <div className="heroactions"><a className="navcta" href="#search">Find Your Domain</a><a className="navcta" href="#features">Explore Nexora</a></div><p className="muted">Internal name registry · Public DNS activation pending</p><div className="trust"><span>✓ Free subdomain goal</span><span>✓ Self-hosted architecture</span><span>✓ No hosting lock-in</span></div></section>
 <section className="features" id="features"><div className="sectiontag">THE PLATFORM</div><h2>Everything starts with a name.</h2><div className="cards">{features.map(([n,t,d])=><article key={n}><span className="num">{n}</span><h3>{t}</h3><p>{d}</p></article>)}</div></section>
 <section className="features" id="workflow"><div className="sectiontag">HOW IT WORKS</div><h2>From idea to configuration.</h2><div className="steps">{[['01','Search','Check a name in the local registry.'],['02','Reserve','Claim an available name.'],['03','Configure','Save your DNS settings.'],['04','Activate','Public DNS requires a delegated parent zone.']].map(([n,t,d])=><article key={n}><span className="num">{n}</span><h3>{t}</h3><p>{d}</p></article>)}</div></section><section className="features"><div className="sectiontag">PRODUCT PREVIEW</div><h2>Built for control.</h2><p className="muted">Earlier application screenshots; Nexora styling is being upgraded.</p><div className="previewgallery"><a href="https://github.com/ayush-barot/domainflow/blob/main/docs/screenshots/workspace.png">View workspace</a><a href="https://github.com/ayush-barot/domainflow/blob/main/docs/screenshots/dns-manager.png">View DNS manager</a><a href="https://github.com/ayush-barot/domainflow/blob/main/docs/screenshots/admin.png">View admin console</a></div></section><section className="roadmap" id="roadmap"><div><div className="sectiontag">BUILDING IN PUBLIC</div><h2>Independent by design.</h2><p>Nexora offers account access, internal name reservations and saved DNS settings. The hosted portal uses HTTPS; public subdomain delegation and DNS publishing are not active.</p></div><a href="https://github.com/ayush-barot/domainflow">Explore the source ↗</a></section>{staticDemo?<section className="workspace" id="workspace"><div className="sectiontag">HOSTED DEMO</div><h2>Explore the workspace</h2><p className="muted">This hosted frontend demonstrates the interface and DNS label validation. Account registration, database operations and public DNS are not connected. Do not enter credentials here.</p><div className="cards">{[['User dashboard','workspace.png'],['DNS manager','dns-manager.png'],['Admin dashboard','admin.png']].map(([title,file])=><article key={file}><h3>{title}</h3><a href={'https://github.com/ayush-barot/domainflow/blob/main/docs/screenshots/'+file}>View tested interface ↗</a></article>)}</div></section>:<section className="features"><h2>Make your next move.</h2><a className="navcta" href="/register">Create your account ↗</a></section>}{!staticDemo&&<NameGenerator/>}<HostingGuides/><Pricing/><section className="features" id="faq"><div className="sectiontag">QUESTIONS</div><h2>Frequently asked questions.</h2><details><summary>Can I register a public domain?</summary><p>No. Reservations are currently internal. Public DNS infrastructure is pending.</p></details><details><summary>Can I host Nexora myself?</summary><p>Yes. Docker Compose and PostgreSQL are supported.</p></details><details><summary>Are paid subscriptions available?</summary><p>No. Billing and pricing are planned, not active.</p></details></section></main><footer><div><strong>nexora.</strong><p>Build beyond boundaries.</p></div><div><a href="#features">Product</a><p><a href="#faq">FAQ</a></p></div><div><a href="https://github.com/ayush-barot/domainflow">GitHub</a><p><a href="https://github.com/ayush-barot/domainflow/blob/main/deploy/DEPLOYMENT.md">Deployment guide</a></p></div><span>Development preview · No live DNS provisioning</span></footer></>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode>{!staticDemo && /^\/admin\/?$/.test(window.location.pathname)?<AdminPage/>:!staticDemo && /^\/(login|register|dashboard|forgot-password|reset-password|verify-email)\/?$/.test(window.location.pathname)?<><header><a className="brand" href="/"><img className="brandicon" src="/nexora.svg" alt=""/> nexora.</a><a href="/">Back to home</a></header><Dashboard/></>:<App/>}</React.StrictMode>);
