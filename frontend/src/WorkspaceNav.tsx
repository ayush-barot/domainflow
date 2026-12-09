import { useEffect, useState } from 'react';

export type NavEntry = { id: string; label: string; icon: string };
const icons: Record<string, string> = {
 overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 globe:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M2 12h20 M12 2c-5 5-5 15 0 20 M12 2c5 5 5 15 0 20',
 chart:'M3 3v18h18 M8 16v-5 M13 16V7 M18 16V4',
 card:'M3 5h18v14H3z M3 9h18 M7 15h4',
 bell:'M5 9a7 7 0 0 1 14 0v5l2 3H3l2-3z M10 20h4',
 activity:'M2 12h5l3-8 4 16 3-8h5',
 code:'M8 6l-6 6 6 6 M16 6l6 6-6 6 M14 3l-4 18',
 settings:'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2',
 help:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M9 9a3 3 0 1 1 4 3c-1 .5-1 2-1 3 M12 18h.01',
 users:'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M2 21v-3a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v3 M17 3a4 4 0 0 1 0 8 M19 14a5 5 0 0 1 3 5v2',
 shield:'M12 2l9 4v6c0 5-5 8-9 10-4-2-9-5-9-10V6z M8 12l3 3 5-6',
};
export function NavIcon({name}:{name:string}){return <svg className="nav-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[name]||icons.overview}/></svg>}
export default function WorkspaceNav({entries}:{entries:NavEntry[]}){
 const [active,setActive]=useState(()=>entries.some(item=>item.id===window.location.hash.slice(1))?window.location.hash.slice(1):entries[0].id);
 useEffect(()=>{const update=()=>setActive(window.location.hash.slice(1)||entries[0].id);window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update)},[entries]);
 return <nav className="workspace-nav" aria-label="Workspace sections">{entries.map(item=><a key={item.id} href={'#'+item.id} aria-current={active===item.id?'location':undefined} onClick={()=>setActive(item.id)}><NavIcon name={item.icon}/><span>{item.label}</span>{active===item.id&&<span className="nav-active-dot" aria-hidden="true"/>}</a>)}</nav>
}
