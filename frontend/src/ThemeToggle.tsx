import {useEffect,useState} from 'react';
function readTheme(){try{return localStorage.getItem('nexora-theme')==='light'}catch{return false}}
export default function ThemeToggle(){
 const [light,setLight]=useState(readTheme);
 useEffect(()=>{document.documentElement.dataset.theme=light?'light':'dark';try{localStorage.setItem('nexora-theme',light?'light':'dark')}catch{}},[light]);
 return <button type="button" className="themebutton theme-toggle" aria-label="Toggle color theme" aria-pressed={light} onClick={()=>setLight(v=>!v)}><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">{light?<path d="M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11z"/>:<><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/></>}</svg><span>{light?'Dark':'Light'}</span></button>
}
