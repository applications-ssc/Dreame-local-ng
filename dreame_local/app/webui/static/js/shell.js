// Gemeinsamer Rahmen: Darstellung hell/dunkel und Verbindungsanzeige im Kopf.
import {chipLabel} from './lib/labels.js';
import {robot} from './lib/state.js';
import {$,ICON,attr,poll,setText} from './ui.js';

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
// Der Verbindungsindikator haengt nur am gemeinsamen Status; Seiten rufen setConn nicht selbst auf.
robot.subscribe((s,failed)=>setConn(failed?null:s,failed));
// Jede Seite startet genau eine Statusabfrage, nachdem sie sich angemeldet hat.
export const pollState=ms=>poll(robot.refresh,ms);
