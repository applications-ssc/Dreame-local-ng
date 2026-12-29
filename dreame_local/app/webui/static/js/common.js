const $=id=>document.getElementById(id);
// Mit Zeitlimit, sonst bleibt poll() bei einer haengenden Anfrage fuer immer stehen. Befehle warten
// serverseitig bis zu 30 s auf den Roboter, deshalb dort mehr Zeit.
async function j(url,opt){
  const c=new AbortController(),t=setTimeout(()=>c.abort(),opt&&opt.method==='POST'?60000:15000);
  let r,s;
  try{r=await fetch(url,{...opt,signal:c.signal});s=await r.text()}
  catch(e){throw c.signal.aborted?new Error('Zeitüberschreitung, der Server antwortet nicht'):e}
  finally{clearTimeout(t)}
  try{return JSON.parse(s)}catch(e){throw new Error(r.ok?s.slice(0,200):'HTTP '+r.status)}
}
const setText=(el,t)=>{if(el.textContent!==t)el.textContent=t};
// Nur schreiben, wenn sich etwas aendert: kein DOM-Rauschen bei jedem Poll.
const put=(el,k,v)=>{if(el[k]!==v)el[k]=v};
const attr=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v)};
const POST=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const ICON=n=>'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-'+n+'"/></svg>';
// Zyklisches Abfragen; pausiert im Hintergrund-Tab und holt beim Zurueckkehren sofort nach.
function poll(fn,ms,lazy){
  let t=null,busy=false;const cur=typeof ms==='function'?ms:()=>ms;
  const run=async()=>{clearTimeout(t);if(!document.hidden&&!busy){busy=true;try{await fn()}catch(e){}busy=false}t=setTimeout(run,cur())};
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)run()});
  if(lazy)t=setTimeout(run,cur());else run();
  return {now:run};
}
// toast(titel, detail?, kind?): Titel fett, Detail darunter in eigener Zeile.
function toast(title,detail,kind){
  kind=kind||'ok';
  const box=$('toasts'),t=document.createElement('div');
  t.className='toast '+kind;
  if(kind==='err')t.setAttribute('role','alert');
  t.innerHTML=ICON(kind==='err'||kind==='warn'?'alert':kind==='info'?'info':'check');
  const s=document.createElement('span'),b=document.createElement('strong');b.textContent=title;s.append(b);
  if(detail){s.append(document.createElement('br'));s.append(document.createTextNode(detail))}
  t.append(s);
  const x=document.createElement('button');x.type='button';x.className='toast-x';x.setAttribute('aria-label','Meldung schließen');x.innerHTML=ICON('x');x.onclick=()=>t.remove();t.append(x);
  box.append(t);while(box.children.length>3)box.firstChild.remove();
  if(kind!=='err')setTimeout(()=>t.remove(),kind==='warn'?8000:4500);
}
// Bestaetigungs-/Eingabedialog (natives <dialog>: Fokusfalle, Esc, Rueckgabe des Fokus).
function ask(o){return new Promise(res=>{
  const d=$('dlg'),ok=$('dlgOk'),inp=$('dlgInput');
  $('dlgTitle').textContent=o.title;
  const b=$('dlgBody');b.replaceChildren();
  for(const line of [].concat(o.body||[])){const p=document.createElement('p');p.textContent=line;b.append(p)}
  $('dlgField').hidden=!o.input;inp.required=!!o.input;
  if(o.input){$('dlgLabel').textContent=o.input.label;inp.value=o.input.value||''}
  ok.textContent=o.confirm||'OK';ok.className='btn '+(o.danger?'danger':'primary');
  $('dlgCancel').onclick=()=>d.close('cancel');
  d.onclick=e=>{if(e.target===d)d.close('cancel')};
  d.onclose=()=>res(d.returnValue==='ok'?(o.input?inp.value.trim():true):null);
  d.returnValue='';d.showModal();
  if(o.input){inp.focus();inp.select()}else (o.danger?$('dlgCancel'):ok).focus();
});}
// Tabs mit Pfeiltasten, Pos1/Ende; die Panels haengen ueber aria-controls an den Tabs.
function initTabs(){
  const tabs=[...document.querySelectorAll('[role=tab]')];
  function selectTab(t,focus){
    tabs.forEach(x=>{const on=x===t;x.setAttribute('aria-selected',on);x.tabIndex=on?0:-1;$(x.getAttribute('aria-controls')).hidden=!on});
    if(focus)t.focus();
  }
  tabs.forEach((t,i)=>{
    t.onclick=()=>selectTab(t);
    t.onkeydown=e=>{
      let n=-1;
      if(e.key==='ArrowRight')n=(i+1)%tabs.length;else if(e.key==='ArrowLeft')n=(i-1+tabs.length)%tabs.length;
      else if(e.key==='Home')n=0;else if(e.key==='End')n=tabs.length-1;
      if(n>=0){e.preventDefault();selectTab(tabs[n],true)}
    };
  });
}
// Befehl an den Roboter; then() holt danach den neuen Stand.
async function sendCmd(body,label,btn,then){
  if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
  try{
    const r=await j('api/command',POST(body));
    if(r.ok===false)throw new Error(r.error||'Befehl abgelehnt');
    toast(label+': gesendet');
  }catch(e){toast(label+' fehlgeschlagen.',e.message,'err')}
  finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}if(then)setTimeout(then,500)}
}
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
  if(sc){sc.hidden=!known;if(known){const raw=s.state||'UNKNOWN';setText($('stateChipText'),CHIP_ST[raw]||(ST_DE_MAP[raw])||raw);attr(sc,'title',raw);attr(sc,'data-ha',s.ha_state||'')}}
}
const CHIP_ST={CHARGING:'Aufladen',SMART_CHARGING:'Aufladen',CHARGING_COMPLETED:'Voll geladen',IDLE:'Bereit',WAITING_FOR_TASK:'Wartet',PAUSED:'Pausiert',
  SWEEPING:'Reinigen',MOPPING:'Reinigen',SWEEPING_AND_MOPPING:'Reinigen',SPOT_CLEANING:'Reinigen',SECOND_CLEANING:'Reinigen',RETURNING:'Rückfahrt',
  ERROR:'Fehler',WASHING:'Wäscht Pads',DRYING:'Trocknet',AUTO_EMPTYING:'Leert Behälter',UPGRADING:'Update',RETURNING_TO_WASH:'Rückfahrt',
  ENTERING_DOCK:'Rückfahrt',LEAVING_DOCK:'Startet',UNKNOWN:'Unbekannt'};
const LBL={
  suction:{quiet:'Leise',standard:'Standard',strong:'Max',turbo:'Turbo'},
  water:{low:'Fast trocken',medium:'Feucht',high:'Nass'},
  mode:{sweeping:'Saugen',mopping:'Wischen',sweeping_and_mopping:'Saugen und Wischen',mopping_after_sweeping:'Wischen nach dem Saugen'},
  state:{UNKNOWN:'Unbekannt',SWEEPING:'Saugt',IDLE:'Bereit',PAUSED:'Pausiert',ERROR:'Fehler',RETURNING:'Fährt zur Basis',CHARGING:'Lädt',MOPPING:'Wischt',
    DRYING:'Trocknet Wischpads',WASHING:'Wäscht Wischpads',RETURNING_TO_WASH:'Fährt zur Waschstation',BUILDING:'Erstellt Karte',SWEEPING_AND_MOPPING:'Saugt und wischt',
    CHARGING_COMPLETED:'Voll geladen',UPGRADING:'Firmware-Update',CLEAN_SUMMON:'Wird zur Reinigung gerufen',STATION_RESET:'Station wird zurückgesetzt',
    RETURNING_INSTALL_MOP:'Fährt zum Anbringen der Wischpads',RETURNING_REMOVE_MOP:'Fährt zum Abnehmen der Wischpads',WATER_CHECK:'Wasserkontrolle',
    CLEAN_ADD_WATER:'Wasser wird nachgefüllt',WASHING_PAUSED:'Wischpad-Reinigung pausiert',AUTO_EMPTYING:'Leert Staubbehälter',REMOTE_CONTROL:'Ferngesteuert',
    SMART_CHARGING:'Lädt (smart)',SECOND_CLEANING:'Zweiter Durchgang',HUMAN_FOLLOWING:'Folgt einer Person',SPOT_CLEANING:'Punktreinigung',
    RETURNING_AUTO_EMPTY:'Fährt zum Entleeren',WAITING_FOR_TASK:'Wartet auf Auftrag',STATION_CLEANING:'Station wird gereinigt',RETURNING_TO_DRAIN:'Fährt zum Abpumpen',
    DRAINING:'Wasser wird abgepumpt',AUTO_WATER_DRAINING:'Wasser wird automatisch abgepumpt',EMPTYING:'Wird entleert',DUST_BAG_DRYING:'Staubbeutel wird getrocknet',
    DUST_BAG_DRYING_PAUSED:'Staubbeutel-Trocknung pausiert',HEADING_TO_EXTRA_CLEANING:'Fährt zur Zusatzreinigung',EXTRA_CLEANING:'Zusatzreinigung',
    FINDING_PET_PAUSED:'Haustiersuche pausiert',FINDING_PET:'Sucht Haustier',SHORTCUT:'Raumliste läuft',MONITORING:'Überwachung',MONITORING_PAUSED:'Überwachung pausiert',
    INITIAL_DEEP_CLEANING:'Erste Tiefenreinigung',INITIAL_DEEP_CLEANING_PAUSED:'Erste Tiefenreinigung pausiert',SANITIZING:'Desinfiziert',
    SANITIZING_WITH_DRY:'Desinfiziert und trocknet',CHANGING_MOP:'Wechselt Wischpads',CHANGING_MOP_PAUSED:'Wischpad-Wechsel pausiert',
    FLOOR_MAINTAINING:'Bodenpflege',FLOOR_MAINTAINING_PAUSED:'Bodenpflege pausiert',REMOTE_PICKUP:'Wird abgeholt',ARRANGING_ITEMS:'Sortiert Gegenstände',
    PET_GUARDING:'Haustier-Bewachung',PET_GUARDING_PAUSED:'Haustier-Bewachung pausiert',INSTALLING_MOP:'Bringt Wischpads an',UNINSTALLING_MOP:'Nimmt Wischpads ab',
    INTELLIGENT_RECHARGING:'Lädt zwischendurch',ASSISTED_CLEANING:'Assistierte Reinigung',ENTERING_DOCK:'Fährt in die Basis',LEAVING_DOCK:'Verlässt die Basis',
    NAVIGATING_TO_CLIMBER:'Fährt zum Treppensteiger',DOCKING_TO_CLIMBER:'Dockt am Treppensteiger an',CLIMBER_DOCKED:'Am Treppensteiger',
    CLIMBER_NAVIGATING:'Fährt mit Treppensteiger',CLIMBING_STAIRS:'Steigt Treppe',CLIMBING_STAIRS_COMPLETED:'Treppe geschafft',CLIMBER_AT_DOCK:'Treppensteiger an Basis',
    CLIMBER_LEAVING_DOCK:'Treppensteiger verlässt Basis'}
};
/* Deutsche Anzeigenamen (Quelle: Tasshack-Übersetzung de.json); Rohwerte bleiben für die API unverändert. */
const lbl=(k,v)=>v==null||v===''?'–':((LBL[k]||{})[v]||(LBL[k]||{})[String(v).toUpperCase()]||v);
const ST_DE_MAP=LBL.state;
// Single Source of Truth fuer den Verbindungs-Indikator im Kopf: genau EIN Poller
// (api/state) in der gemeinsamen Shell speist Pill, Akku- und Status-Chip auf
// jeder Seite. Seiten-Skripte rufen setConn nicht selbst auf.
poll(async()=>{
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');setConn(s,false)}
  catch(e){setConn(null,true)}
},5000);
