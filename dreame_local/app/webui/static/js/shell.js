// Gemeinsamer Rahmen: Darstellung hell/dunkel und Verbindungsanzeige im Kopf.
import {useRobot} from './lib/api.js';
import {chipLabel} from './lib/labels.js';
import {robot} from './lib/state.js';
import {$,ICON,attr,poll,put,setText} from './ui.js';

(function(){
  const root=document.documentElement,mq=matchMedia('(prefers-color-scheme: dark)'),btn=$('theme');
  const eff=()=>root.dataset.theme||(mq.matches?'dark':'light');
  const paint=()=>{const dark=eff()==='dark';btn.setAttribute('aria-label',dark?'Helles Design verwenden':'Dunkles Design verwenden');btn.innerHTML=ICON(dark?'sun':'moon')};
  btn.onclick=()=>{const n=eff()==='dark'?'light':'dark';root.dataset.theme=n;try{localStorage.setItem('dl-theme',n)}catch(e){}paint()};
  mq.addEventListener('change',paint);paint();
})();
function setConn(s,failed){
  const k=failed?'lost':(s&&s.online?'online':'offline');
  attr($('conn'),'data-s',k);
  setText($('connText'),{lost:'Add-on nicht erreichbar',online:'Roboter online',offline:'Roboter offline'}[k]);
  attr($('conn'),'title',s&&s.clients&&s.clients.length?s.clients.map(c=>c.client_id).join(', '):'keine MQTT-Clients');
  const known=!failed&&s&&s.online&&s.state!==undefined;
  const bc=$('battChip'),sc=$('stateChip');
  if(bc){const b=s&&s.battery;bc.hidden=!(known&&b!=null);if(!bc.hidden){setText($('battChipText'),b+' %');attr(bc,'data-low',b<20);attr(bc,'title','Akkustand '+b+' %')}}
  if(sc){sc.hidden=!known;if(known){const raw=s.state||'UNKNOWN';setText($('stateChipText'),chipLabel(raw));attr(sc,'title',raw);attr(sc,'data-ha',s.ha_state||'')}}
}
// Auswahl des Roboters: je Tab (sessionStorage), damit ein zweiter Tab die Seite nicht umschaltet;
// localStorage merkt die letzte Wahl fuer neue Tabs.
let robotId='';
const store=did=>{for(const s of ['sessionStorage','localStorage'])try{did?window[s].setItem('dl-robot',did):window[s].removeItem('dl-robot')}catch(e){}};
try{robotId=sessionStorage.getItem('dl-robot')||localStorage.getItem('dl-robot')||'';if(robotId)sessionStorage.setItem('dl-robot',robotId)}catch(e){}
useRobot(robotId);
function syncRobots(s,failed){
  if(failed){
    // Der gewaehlte Roboter ist weg: neu laden, statt Befehle still an einen anderen zu schicken.
    if(robotId&&robot.error&&robot.error.code==='unknown_robot'){store('');location.reload()}
    return;
  }
  // Ab der ersten Antwort nennt jede Anfrage den angezeigten Roboter.
  if(!robotId&&s.did!=='unknown'){robotId=s.did;useRobot(robotId);try{sessionStorage.setItem('dl-robot',robotId)}catch(e){}}
  const sel=$('robotSel'),list=s.robots||[],sig=JSON.stringify(list);
  put(sel,'hidden',list.length<2);
  if(sel.dataset.sig===sig||document.activeElement===sel)return;
  sel.dataset.sig=sig;
  sel.replaceChildren(...list.map(r=>new Option(r.name+(r.online?'':' (offline)'),r.did,false,r.did===s.did)));
  sel.onchange=()=>{store(sel.value);location.reload()};
}
robot.subscribe(syncRobots);
// Der Verbindungsindikator haengt nur am gemeinsamen Status; Seiten rufen setConn nicht selbst auf.
robot.subscribe((s,failed)=>setConn(failed?null:s,failed));
// Jede Seite startet genau eine Statusabfrage, nachdem sie sich angemeldet hat.
export const pollState=ms=>poll(robot.refresh,ms);
