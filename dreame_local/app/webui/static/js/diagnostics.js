let last={},diagData=null,diagSig='',propSig='';
const PROP_DE={STATE:'Status',ERROR:'Fehlercode',BATTERY_LEVEL:'Akkustand',CHARGING_STATUS:'Ladestatus',STATUS:'Betriebsstatus',CLEANING_TIME:'Reinigungszeit',
  CLEANED_AREA:'Gereinigte Fläche',SUCTION_LEVEL:'Saugstärke',WATER_VOLUME:'Wischfeuchtigkeit',WETNESS_LEVEL:'Feuchtigkeitsstufe',CLEANING_MODE:'Reinigungsmodus',
  TASK_STATUS:'Auftragsstatus',CHILD_LOCK:'Kindersicherung',CARPET_BOOST:'Teppichverstärkung',CARPET_SENSITIVITY:'Teppich-Empfindlichkeit',
  CARPET_RECOGNITION:'Teppicherkennung',VOLUME:'Lautstärke',DND:'Nicht stören',DND_START:'Nicht stören ab',DND_END:'Nicht stören bis',TIMEZONE:'Zeitzone',
  SERIAL_NUMBER:'Seriennummer',VERSION:'Version',MAP_NAME:'Kartenname',SELF_WASH_BASE_STATUS:'Status der Waschstation',DRAINAGE_STATUS:'Abpump-Status',
  MAIN_BRUSH_LEFT:'Hauptbürste (Rest %)',MAIN_BRUSH_TIME_LEFT:'Hauptbürste (Restzeit h)',SIDE_BRUSH_LEFT:'Seitenbürste (Rest %)',SIDE_BRUSH_TIME_LEFT:'Seitenbürste (Restzeit h)',
  FILTER_LEFT:'Filter (Rest %)',FILTER_TIME_LEFT:'Filter (Restzeit h)',SENSOR_DIRTY_LEFT:'Sensoren (Rest %)',SENSOR_DIRTY_TIME_LEFT:'Sensoren (Restzeit h)',
  MOP_PAD_LEFT:'Wischpad (Rest %)',MOP_PAD_TIME_LEFT:'Wischpad (Restzeit h)',TOTAL_CLEANING_TIME:'Gesamte Reinigungszeit',TOTAL_CLEANED_AREA:'Gesamte gereinigte Fläche',
  CLEANING_COUNT:'Anzahl Reinigungen',FIRST_CLEANING_DATE:'Erste Reinigung',AUTO_EMPTY_STATUS:'Absaugstation-Status',DUST_BAG_STATUS:'Staubbeutel-Status',
  CLEAN_WATER_TANK_STATUS:'Frischwassertank-Status',DIRTY_WATER_TANK_STATUS:'Schmutzwassertank-Status',DETERGENT_STATUS:'Reinigungsmittel-Status',
  AUTO_EMPTY_FREQUENCY:'Absaug-Häufigkeit',MOP_IN_STATION:'Wischpad in Station',MOP_PAD_INSTALLED:'Wischpad angebracht',WIFI_INFO:'WLAN-Info',ROBOT_TIME:'Roboterzeit'};
const nice=k=>{if(PROP_DE[k])return PROP_DE[k];const t=String(k).toLowerCase().replace(/_/g,' ');return t.charAt(0).toUpperCase()+t.slice(1)};
const VAL_DE={SUCTION_LEVEL:['suction',['quiet','standard','strong','turbo']],WATER_VOLUME:['water',[null,'low','medium','high']]};
function propVal(k,v,s){
  const t=valText(v);if(v==null||v==='')return t;
  if(k==='STATE'&&s.state&&s.state!=='UNKNOWN')return t+' ('+lbl('state',s.state)+')';
  const m=VAL_DE[k];if(m&&m[1][v])return t+' ('+lbl(m[0],m[1][v])+')';
  return t}
const cell=(tag,text,cls,scope)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;if(scope)e.scope=scope;return e};
function valText(v){return v==null||v===''?'–':typeof v==='object'?JSON.stringify(v):String(v)}
function applyState(s,failed){
  if(!s)return;
  $('ver').textContent=s.version?'v'+s.version:'';
  const props=s.props||{},sig=JSON.stringify(props);
  if(sig===propSig)return;propSig=sig;
  $('propBody').replaceChildren(...Object.entries(props).map(([k,v])=>{
    const tr=document.createElement('tr');tr.append(cell('th',nice(k),'','row'),cell('td',propVal(k,v,s)));return tr}));
  $('log').textContent=JSON.stringify(props,null,1);
}
async function tick(){
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');last=s;applyState(s,false)}
  catch(e){applyState(last.state!==undefined?last:null,true)}
}
function fillList(ul,items){ul.replaceChildren(...items)}
function li(text,cls){const e=document.createElement('li');e.textContent=text;if(cls)e.className=cls;return e}
function sizeText(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':(n/1024).toFixed(1)+' KB'}
const WHEN=new Intl.DateTimeFormat('de-DE',{dateStyle:'short',timeStyle:'medium'});
// Zeichenketten, die gueltiges JSON (Objekt/Array) enthalten, rekursiv als Objekt darstellen (nur Anzeige).
function deepParse(v,d){
  d=d||0;
  if(d>8)return v;
  if(typeof v==='string'){
    const t=v.trim(),c=t.charAt(0);
    if((c==='{'||c==='[')&&/[}\]]$/.test(t)){try{return deepParse(JSON.parse(t),d+1)}catch(e){}}
    return v;
  }
  if(Array.isArray(v))return v.map(x=>deepParse(x,d+1));
  if(v&&typeof v==='object'){const o={};for(const k in v)o[k]=deepParse(v[k],d+1);return o}
  return v;
}
function evBody(rest){return JSON.stringify(deepParse(rest))}
function evLine(e){const {ts,kind,...rest}=e;return ts+' '+kind+' '+evBody(rest)}
// command_result unter das zugehoerige command (gleiche id) gruppieren; ohne passendes command in der Anzeige bleibt es eigenstaendig.
function groupEvents(ev){
  const cmds=new Map();
  for(const e of ev)if(e.kind==='command'&&e.id!=null&&!cmds.has(e.id))cmds.set(e.id,{e,res:[]});
  const out=[];
  for(const e of ev){
    if(e.kind==='command_result'&&cmds.has(e.id)){cmds.get(e.id).res.push(e);continue}
    out.push(e.kind==='command'&&cmds.has(e.id)&&cmds.get(e.id).e===e?cmds.get(e.id):{e,res:[]});
  }
  for(const g of out)g.res.reverse();
  return out;
}
const groupLines=g=>[evLine(g.e),...g.res.map(r=>'  └> '+evLine(r))].join('\n');
async function copyText(text,label){
  let ok=false;
  try{if(navigator.clipboard&&window.isSecureContext){await navigator.clipboard.writeText(text);ok=true}}catch(e){}
  if(!ok){
    const ta=document.createElement('textarea');ta.value=text;ta.setAttribute('readonly','');
    ta.style.cssText='position:fixed;left:-9999px;top:0';document.body.appendChild(ta);ta.select();
    try{ok=document.execCommand('copy')}catch(e){}
    ta.remove();
  }
  toast(ok?label+' kopiert':'Kopieren nicht möglich',null,ok?'ok':'err');
}
function shownEvents(){const n=Number($('evCount').value)||25;return((diagData&&diagData.events)||[]).slice(0,n)}
function renderEvents(){
  if(!diagData)return;
  const ev=shownEvents();
  fillList($('dEvents'),ev.length?groupEvents(ev).map(g=>{
    const e=g.e;
    const {ts,kind,...rest}=e;const row=document.createElement('li');
    const t=document.createElement('time');t.textContent=ts;
    const k=document.createElement('b');k.textContent=kind;
    const full=evBody(rest);
    const r=document.createElement('span');r.textContent=full.length>4200?full.slice(0,4200)+' …':full;
    const b=document.createElement('button');b.type='button';b.className='btn sm quiet cp';b.title='Eintrag kopieren';b.innerHTML=ICON('copy');
    b.setAttribute('aria-label','Ereignis '+kind+' '+ts+' kopieren');
    b.onclick=()=>copyText(groupLines(g),'Ereignis');
    row.append(t,k,b,r);
    for(const x of g.res){
      const {ts:xt,kind:xk,...xr}=x,d=document.createElement('div');d.className='res';
      const rt=document.createElement('time');rt.textContent=xt;
      const rs=document.createElement('span');const xb=evBody(xr);rs.textContent=xb.length>4200?xb.slice(0,4200)+' …':xb;
      d.innerHTML=ICON('reply');d.append(rt,rs);row.append(d);
    }
    return row}):[li('keine Ereignisse')]);
}
async function diag(force){
  if(force!==true&&!$('evAuto').checked)return;
  try{
    const d=await j('api/diagnostics');
    $('diagErr').hidden=true;
    const sig=JSON.stringify(d);
    if(sig===diagSig)return;diagSig=sig;diagData=d;
    const ev=d.events||[];
    $('diagSum').textContent=ev.length?'· '+ev.length+' Ereignisse, zuletzt '+ev[0].ts:'· keine Ereignisse';
    fillList($('dClients'),(d.clients||[]).length?d.clients.map(c=>li(c.client_id+'  '+(c.peer||'')+'  '+(c.topics||[]).join(', '))):[li('keine MQTT-Clients')]);
    const ups=(d.uploads||[]).slice(0,25);
    $('upEmpty').hidden=!!ups.length;$('upWrap').hidden=!ups.length;
    $('dUploads').replaceChildren(...ups.map(u=>{
      const tr=document.createElement('tr');
      tr.append(cell('td',u.name,'mono'),cell('td',sizeText(u.size),'num'),cell('td',WHEN.format(new Date(u.mtime*1000))));return tr}));
    renderEvents();
  }catch(e){$('diagErr').hidden=false}
}
initTabs();
$('rawToggle').onchange=()=>{const raw=$('rawToggle').checked;$('log').hidden=!raw;$('propWrap').hidden=raw};
try{const v=localStorage.getItem('dl-evcount');if(v&&[...$('evCount').options].some(o=>o.value===v))$('evCount').value=v}catch(e){}
try{if(localStorage.getItem('dl-evauto')==='0')$('evAuto').checked=false}catch(e){}
$('evAuto').onchange=()=>{try{localStorage.setItem('dl-evauto',$('evAuto').checked?'1':'0')}catch(e){}if($('evAuto').checked)diag(true)};
$('evCopyAll').onclick=()=>{const ev=shownEvents();if(!ev.length){toast('Keine Ereignisse zum Kopieren',null,'err');return}copyText(groupEvents(ev).map(groupLines).join('\n'),'Liste')};
$('evCount').onchange=()=>{try{localStorage.setItem('dl-evcount',$('evCount').value)}catch(e){}renderEvents()};
const send=(body,label,btn)=>sendCmd(body,label,btn,()=>{tick();diag()});
document.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=()=>send({action:b.dataset.cmd},b.textContent.trim(),b));
$('mapreq').onclick=async()=>{
  const btn=$('mapreq');btn.disabled=true;
  try{
    const s=last.did!==undefined?last:await j('api/state');
    const frame=JSON.stringify({req_type:1,frame_type:'I',force_type:1,time:Date.now()});
    await send({method:'action',params:{did:String(s.did),siid:6,aiid:1,in:[{piid:2,value:frame}]}},'Karte anfordern');
  }catch(e){toast('Karte anfordern fehlgeschlagen.',e.message,'err')}
  btn.disabled=false;setTimeout(diag,1000);
};
$('mapcheck').onclick=async()=>{
  const out=$('mapcheckout');out.hidden=false;out.textContent='Prüfe …';
  try{const r=await j('api/mapcheck');out.textContent=(r.ok?'Kartenblob gültig.\n':'Kartenblob nicht gültig: '+(r.error||'unbekannt')+'\n')+JSON.stringify(r,null,2)}
  catch(e){out.textContent='Kartenprüfung fehlgeschlagen: '+e.message}
};
$('refresh').onclick=()=>{tick();diag(true)};
poll(tick,3000);poll(diag,5000);
