const palette=['#4c78a8','#f58518','#54a24b','#b279a2','#72b7b2','#e45756','#9d755d','#bab0ac'];
let viewPref=(()=>{try{return localStorage.getItem('mapView')||'auto'}catch(e){return 'auto'}})();
const setViewPref=v=>{viewPref=v;try{localStorage.setItem('mapView',v)}catch(e){}};
let mapVer='',data=null,selected=new Set(),splitMode=false,splitPts=[],splitRoom=null;
let zones={line:[],rect:[],mop:[]},cleanZones=[],zoneMode=null,editRef=null,zoneExtra={},zonesDirty=false;
let roomsSig='',zsig='',pathSig='',zkey='',dimKey='',inflight=false,pending=null,holdZones=0,zoomF=1,rotA=0,U=1,UL=1,cursor=null,kbdMode=false,mouse=null,robotState={},loadFailed=false,imgFailed=false;
const ZOOMS=[1,1.5,2,3,4,6,8],ZMAX=8;
const ZONE_NAMES={nogo:'Sperrzone',nomop:'Wisch-Verbot',wall:'Virtuelle Wand',clean:'Reinigungszone'};
const rotbox=$('rotbox'),img=$('mapimg'),overlay=$('overlay'),viewport=$('viewport'),zoomer=$('zoomer'),listEl=$('roomlist'),hint=$('hint');
const gRooms=$('gRooms'),gZones=$('gZones'),gRobot=$('gRobot'),gMarkers=$('gMarkers'),gDraft=$('gDraft'),gEdit=$('gEdit'),pathLine=$('pathLine'),hatch=$('hatch'),furnChk=$('furnChk');
const roomEls=new Map();
const NS='http://www.w3.org/2000/svg';
const svg=(tag,a)=>{const n=document.createElementNS(NS,tag);for(const k in a)n.setAttribute(k,a[k]);return n};
const plural=(n,one,many)=>n+' '+(n===1?one:many);

function colorFor(id){return palette[(Number(id)-1+palette.length)%palette.length]}
function toPx(x,y){return [(x-data.origin[0])/data.grid,data.height-1-(y-data.origin[1])/data.grid]}
function toMap(px,py){return [Math.round(data.origin[0]+px*data.grid),Math.round(data.origin[1]+(data.height-1-py)*data.grid)]}
let showHidden=(()=>{try{return localStorage.getItem('showHiddenRooms')==='1'}catch(e){return false}})();
// Ausgeblendete Raeume (delsr) werden nicht gezeichnet und nicht gelistet, ausser der Umschalter ist an.
function visibleRooms(){return ((data&&data.rooms)||[]).filter(r=>showHidden||!r.hidden)}
// Nachbarschaft laut seg_inf.nei_id: true/false, null = keine Daten (dann keine Warnung)
function adjacent(a,b){
  const ra=((data&&data.rooms)||[]).find(r=>r.id===a),rb=((data&&data.rooms)||[]).find(r=>r.id===b);
  const na=ra&&ra.nei,nb=rb&&rb.nei;
  if(!na&&!nb)return null;
  return (na||[]).includes(b)||(nb||[]).includes(a);
}
function roomName(id){const r=((data&&data.rooms)||[]).find(x=>x.id===id);return (r&&r.name)||('Raum '+id)}
function svgPt(ev){const p=overlay.createSVGPoint();p.x=ev.clientX;p.y=ev.clientY;const q=p.matrixTransform(overlay.getScreenCTM().inverse());return [Math.max(0,Math.min(data.width,q.x)),Math.max(0,Math.min(data.height,q.y))]}

// ---- Laden
function setStage(kind,msg){
  const box=$('stageMsg');
  put(viewport,'hidden',!!kind);put(box,'hidden',!kind);
  if(!kind)return;
  box.replaceChildren();
  const h=document.createElement('h2'),p=document.createElement('p'),row=document.createElement('div');row.className='actions';
  const btn=(label,fn,cls)=>{const b=document.createElement('button');b.type='button';b.className='btn '+(cls||'');b.textContent=label;b.onclick=fn;row.append(b)};
  if(kind==='nomap'){
    h.textContent='Noch keine Karte';p.textContent='Der Roboter hat noch keine Karte hochgeladen. Mit „Karte anfordern“ bittet das Add-on ihn darum.';
    btn('Karte anfordern',requestMap,'primary');btn('Erneut prüfen',()=>load(true));
    $('maphint').textContent='Keine Karte vorhanden';
  }else{
    h.textContent='Karte konnte nicht geladen werden';p.textContent=msg||'Unbekannter Fehler.';
    btn('Erneut versuchen',()=>{mapVer='';load(true)},'primary');
    $('maphint').textContent='Karte nicht verfügbar';
  }
  box.append(h,p,row);
}
function syncZones(){
  const z=data.zones||{};
  zones={line:(z.line||[]).map(a=>a.slice(0,4)),rect:(z.rect||[]).map(a=>a.slice(0,4)),mop:(z.mop||[]).map(a=>a.slice(0,4))};
  zoneExtra={nocpt:z.nocpt||[],addcpt:z.addcpt||[]};
  zd.reset();if(editRef&&editRef.k!=='clean')editRef=null;
  zsig=JSON.stringify(z);zkey='';
}
async function load(force){
  try{
    const d=await j('api/rooms?t='+Date.now()+'&view='+viewPref);
    loadFailed=false;
    if(!d.ok){data=null;roomsSig='';setStage('nomap',d.error);renderLists();return}
    data=d;
    const nz=JSON.stringify(d.zones||{});
    if(force){syncZones();cleanZones=[];editRef=null;zonesDirty=false;holdZones=0}
    else if(!zonesDirty&&Date.now()>holdZones&&nz!==zsig)syncZones();
    if(!imgFailed)setStage(null);
    fillMaps(d.maps);
    const hid=(d.rooms||[]).filter(r=>r.hidden).map(r=>r.id).join('.');
    const ver=d.view+'-'+d.map_id+'-'+d.mtime+'-'+d.width+'x'+d.height+'-h'+hid+(showHidden?'a':'');
    if(ver!==mapVer){mapVer=ver;imgFailed=false;img.src='api/map.png?v='+encodeURIComponent(ver)+'&view='+d.view+(showHidden?'&hidden=1':'')}
    const mn=$('mapName'),nm=d.view==='live'?'Live Karte (#'+d.map_id+', '+d.width+' x '+d.height+'), nur Ansicht':mapTitle(d.map_id,d.map_name,d.width,d.height);mn.title=nm;mn.hidden=false;
    const dk=d.width+'x'+d.height;
    rotA=[90,180,270].includes(d.map_angle)?d.map_angle:0;
    const dk2=dk+'@'+rotA;
    if(dk2!==dimKey){dimKey=dk2;overlay.setAttribute('viewBox','0 0 '+d.width+' '+d.height);layoutMap()}
    render();
    checkPending();
  }catch(e){
    if(!data){setStage('error',e.message)}
    else if(!loadFailed){toast('Aktualisierung fehlgeschlagen.',e.message+' – neuer Versuch läuft.','warn')}
    loadFailed=true;
  }
}
img.addEventListener('load',()=>img.classList.add('ready'));
img.addEventListener('error',()=>{imgFailed=true;setStage('error','Das Kartenbild konnte nicht geladen werden.')});

// ---- Darstellung
// Auswahl auf existierende Raeume beschraenken (z. B. nach Zusammenfuehren/Teilen).
function pruneSelection(sel,rooms){const ids=new Set((rooms||[]).map(r=>r.id));for(const id of [...sel]) if(!ids.has(id)) sel.delete(id)}
function render(){
  if(!data) return;
  const vis=visibleRooms();
  pruneSelection(selected,vis);
  const hn=(data.rooms||[]).filter(r=>r.hidden).length,sh=$('showHidden');
  put(sh,'hidden',!hn);
  // Symbol zeigt den Folgezustand: Raeume verborgen -> offenes Auge (anzeigen), sonst geschlossenes (verbergen)
  const shKey=showHidden+':'+hn;
  if(sh.dataset.k!==shKey){
    sh.dataset.k=shKey;
    sh.innerHTML=ICON(showHidden?'eye-off':'eye')+'<span>'+hn+'</span>';
    const lab=showHidden?'Ausgeblendete Räume verbergen ('+hn+')':'Ausgeblendete Räume anzeigen ('+hn+')';
    sh.title=lab;sh.setAttribute('aria-label',lab);
  }
  const rs=showHidden+'#'+vis.map(r=>r.id+':'+(r.name||'')+':'+(r.color||'')+':'+r.bbox.join(',')+':'+JSON.stringify(r.attrs||{})).join('|');
  if(rs!==roomsSig){roomsSig=rs;buildRooms()}
  drawPath();drawRobot();
  if(drawZones())renderZoneList();
  applySelection();applyZoneUI();drawDraft();
}
// Reihenfolge-Sortierwert: Frame-cleanset (belegt) vor cleanareaorder der Kartenliste.
// Der Wert ist ein Sortierschluessel (z. B. 10, 11, 12), keine Rangzahl; die Nummer vor dem
// Raumnamen ist sein Rang unter allen Raeumen mit Wert.
// Die Position aus cleanareaorder (das schreibt die Oberflaeche beim Umreihen, wie HA) hat Vorrang; bis die Karte neu
// kommt, gilt die lokal gesetzte Position (orderOv).
const orderOv=new Map();
function orderKey(r){
  if(orderOv.has(r.id))return orderOv.get(r.id);
  const a=r.attrs||{},o=(a.settings||[]).find(x=>x.key==='order');
  const v=typeof a.order_map==='number'?a.order_map:(o&&o.value!=null?o.value:null);
  return typeof v==='number'?v:null;
}
const canOrder=r=>typeof (r.attrs||{}).order_map==='number';
const orderSig=()=>JSON.stringify(((data&&data.rooms)||[]).map(r=>[r.id,(r.attrs||{}).order_map]));
function timesOf(r){const t=((r.attrs||{}).settings||[]).find(x=>x.key==='times');return t&&typeof t.value==='number'?t.value:null}
function orderRanks(rooms){
  const k=rooms.map(r=>[orderKey(r),r.id]).filter(x=>x[0]!=null).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  return new Map(k.map((x,i)=>[x[1],i+1]));
}
const SORT_DEF={order:'asc',name:'asc',times:'desc',id:'asc'};
let sortDirs=(()=>{try{return JSON.parse(localStorage.getItem('roomSortDirs')||'{}')||{}}catch(e){return {}}})();
function sortDir(){const d=sortDirs[sortKey];return d==='asc'||d==='desc'?d:(SORT_DEF[sortKey]||'asc')}
let sortKey=(()=>{try{const v=localStorage.getItem('roomSort');return v&&v!=='manual'?v:'order'}catch(e){return 'order'}})();
function applySort(){
  const rooms=visibleRooms();
  put($('sortbar'),'hidden',rooms.length<2);
  const sel=$('roomSort');if(sel.value!==sortKey)sel.value=sortKey;
  const cmpNum=(a,b,desc)=>a==null?(b==null?0:1):b==null?-1:(desc?b-a:a-b);
  const nm=r=>(r.name||'Raum '+r.id);
  const desc=sortDir()==='desc',sg=desc?-1:1;
  const cmp={
    order:(a,b)=>cmpNum(orderKey(a),orderKey(b),desc),
    name:(a,b)=>sg*nm(a).localeCompare(nm(b),'de',{numeric:true,sensitivity:'base'}),
    times:(a,b)=>cmpNum(timesOf(a),timesOf(b),desc),
    id:(a,b)=>sg*(a.id-b.id),
  }[sortKey]||(()=>0);
  const bt=$('sortDir');
  bt.innerHTML=ICON(desc?'sort-desc':'sort-asc');
  const lab=(desc?'Absteigend':'Aufsteigend')+' sortiert, Richtung umkehren';
  bt.setAttribute('aria-label',lab);bt.title=lab;
  const sorted=[...rooms].sort((a,b)=>cmp(a,b)||cmpNum(orderKey(a),orderKey(b))||a.id-b.id);
  listEl.append(...sorted.map(r=>roomEls.get(r.id)&&roomEls.get(r.id).li).filter(Boolean));
  listEl.classList.toggle('can-order',sortKey==='order'&&!desc);
}
$('showHidden').onclick=()=>{showHidden=!showHidden;try{localStorage.setItem('showHiddenRooms',showHidden?'1':'0')}catch(e){}if(data)load(false)};
$('sortDir').onclick=()=>{sortDirs[sortKey]=sortDir()==='asc'?'desc':'asc';try{localStorage.setItem('roomSortDirs',JSON.stringify(sortDirs))}catch(e){}applySort()};
$('roomSort').onchange=()=>{sortKey=$('roomSort').value;try{localStorage.setItem('roomSort',sortKey)}catch(e){}applySort()};
// Bodenart direkt am Raum: Auswahl im Chip; nach einer Aenderung kommt der Bestaetigungsdialog.
// Werte (material,direction) wie mapactions.build_map_payload('set_floor'): Holz horizontal/vertikal, Fliese.
const FLOORS=[['0,0','Kein Material'],['1,0','Holz · horizontal'],['1,1','Holz · vertikal'],['2,0','Fliese'],['5,0','Mittel- bis Hochflorteppich'],['6,0','Kurzflorteppich'],['7,0','Teppich']];
const FLOOR_UNVERIFIED=new Set([0,5,6,7]); // Nutzlast nach Tasshack, am MOVA noch nicht geprüft
function floorValue(a){
  if(a.floor_code===2)return '2,0';
  if([0,5,6,7].includes(a.floor_code))return a.floor_code+',0';
  if(a.floor_code===1)return /^vert/.test(a.direction||'')?'1,1':'1,0';
  return '';
}
// Individuelle Reinigung: Wiederholungen, Modus, Saugkraft und Feuchtigkeit je Raum. Die Werte liegen am Roboter
// (Frame-cleanset, Tasshack set_custom_cleaning); eine Aenderung geht per set_cleanset als {"customeClean":[...]} an ihn.
// Ohne Individuelle Reinigung sind die Felder ausgegraut und die globalen Parameter der Uebersicht gelten.
const CS_MODES={0:'Saugen',1:'Wischen',2:'Wischen und Saugen'};
const wetBand=v=>v<=5?'Fast trocken':v>=27?'Nass':'Feucht';
const csPick=new Map(),csSig=new Map();
const cgOn=()=>!!robotState.cleangenius&&robotState.cleangenius!=='off';
const ccOn=()=>robotState.customized_cleaning===true&&!cgOn();
const CS_ROUTES={1:'Standard',2:'Intensiv',3:'Tief'};
function csVal(r,k){
  const p=csPick.get(r.id);if(p&&p[k]!=null)return p[k];
  const a=r.attrs||{},c=a.cleanset;
  if(k==='wetness')return a.wetness!=null?a.wetness:null;
  if(k==='route')return a.route!=null?a.route:null;
  if(!Array.isArray(c))return null;
  const i={suction:0,times:2,mode:4}[k];
  return typeof c[i]==='number'?c[i]:null;
}
async function csSend(r,k,v,label){
  const ok=await post({action:'set_cleanset',rooms:{[r.id]:{[k]:v}}},label);
  if(ok){const p=csPick.get(r.id)||{};p[k]=v;csPick.set(r.id,p)}
  return ok;
}
const CS_META={
  times:['Wiederholungen','Wiederholungen der Reinigung'],
  mode:['Modus','Modus (Saugen, Wischen oder beides)'],
  suction:['Saugkraft','Saugkraft 0 bis 3 (0 Leise, 1 Standard, 2 Max, 3 Turbo)'],
  wetness:['Feuchtigkeit','Feuchtigkeit 1 bis 32 (1–5 fast trocken, 6–26 feucht, 27–32 nass)'],
  route:['Route','Route (Standard, Intensiv, Tief); nur im Modus Wischen']
};
function csControl(r,k,name){
  const wrap=document.createElement('span');wrap.className='chip2 floor parsel cs';
  const ic=document.createElement('span');ic.className='tic';
  ic.innerHTML=k==='mode'?ICON('vac')+ICON('mop'):k==='wetness'||k==='route'?ICON('mop'):k==='suction'?ICON('vac'):'';
  let el;
  if(k==='wetness'){
    el=document.createElement('input');el.type='number';el.min=1;el.max=32;el.step=1;el.className='floorsel csnum';
  }else{
    el=document.createElement('select');el.className='floorsel';
    const opts=k==='times'?[1,2,3].map(n=>[n,n+'x']):k==='suction'?[0,1,2,3].map(n=>[n,String(n)]):k==='route'?Object.entries(CS_ROUTES):Object.entries(CS_MODES);
    for(const [v,l] of opts)el.append(new Option(l,v));
  }
  el.dataset.cs=k;el.dataset.id=r.id;
  el.setAttribute('aria-label',CS_META[k][0]+' von „'+name+'“');
  wrap.title=CS_META[k][1]+(ccOn()?'':' (nur mit Individueller Reinigung)');
  wrap.append(ic,el);fillCs(el,r);
  el.onchange=async()=>{
    const raw=el.value;if(raw==='')return;
    let v=Number(raw);
    if(k==='wetness')v=Math.max(1,Math.min(32,Math.round(v)));
    el.title=k==='wetness'?wetBand(v):'';
    const ok=await csSend(r,k,v,CS_META[k][0]+' von „'+name+'“');
    if(!ok)fillCs(el,r);
    else if(k==='mode')syncParams();
  };
  return wrap;
}
function fillCs(el,r){
  const k=el.dataset.cs,v=csVal(r,k);
  if(v==null){if(el.tagName==='SELECT')el.selectedIndex=-1;else el.value='';}
  else el.value=v;
  if(k==='wetness')el.title=v!=null?wetBand(v):'';
  const off=!ccOn()||(k==='route'&&csVal(r,'mode')!==1);
  el.disabled=off;
  el.closest('.cs').classList.toggle('off',off);
}
function syncParams(){
  listEl.querySelectorAll('[data-cs]').forEach(el=>{
    const r=roomEls.get(Number(el.dataset.id));
    if(r&&document.activeElement!==el)fillCs(el,r.r);
  });
  const sw=$('ccSw');if(sw){if(document.activeElement!==sw)sw.checked=ccOn();sw.disabled=cgOn();$('ccWrap').title=cgOn()?'Bei eingeschaltetem CleanGenius nicht verfügbar':'Raumwerte statt der globalen Reinigungsparameter verwenden'}
  put($('ccWrap'),'hidden',robotState.customized_cleaning==null);
}
function floorSelect(r,name){
  const a=r.attrs||{},cur=floorValue(a);
  const sel=document.createElement('select');sel.className='chip2 floor floorsel';
  sel.setAttribute('aria-label','Bodenart von „'+name+'“');sel.title='Bodenart ändern';
  if(!cur){const o=document.createElement('option');o.value='';o.textContent='Bodenart –';o.disabled=true;sel.append(o)}
  for(const [v,l] of FLOORS){const o=document.createElement('option');o.value=v;o.textContent=l;sel.append(o)}
  sel.value=cur;
  sel.onchange=async()=>{
    const v=sel.value,label=sel.options[sel.selectedIndex].textContent;
    const [material,direction]=v.split(',').map(Number);
    const body=['Neue Bodenart: '+label+'.'];
    if(FLOOR_UNVERIFIED.has(material))body.push('Diese Bodenart ist am Roboter noch nicht geprüft (Format nach der Tasshack-Integration). Prüfe danach die Raumnamen.');
    const ok=await ask({title:'Bodenart von „'+name+'“ setzen?',body,confirm:'Setzen'});
    if(ok)await post({action:'set_floor',id:r.id,material,direction},'Bodenart');
    sel.value=cur;
  };
  return sel;
}
// Raumtyp direkt am Raum: Auswahl im Chip, danach Bestaetigungsdialog. Sendet nsr (Repo-Form) mit
// bisherigem Namen und Index; Wirkung am Roboter noch nicht belegt, Typen nach Tasshack.
function typeSelect(r,name){
  const a=r.attrs||{},types=(data&&data.room_types)||{},cur=a.type!=null?String(a.type):'';
  const wrap=document.createElement('span');wrap.className='chip2 unsure typechip';
  const ic=document.createElement('span');ic.className='tic';ic.innerHTML=ICON('rt-'+(cur in types?cur:'0'));
  const sel=document.createElement('select');sel.className='floorsel';
  sel.setAttribute('aria-label','Raumtyp von „'+name+'“');wrap.title='Raumtyp ändern (noch nicht am Roboter belegt)';
  if(!(cur in types)){const o=document.createElement('option');o.value='';o.textContent=cur!==''?'Code '+cur:'–';o.disabled=true;sel.append(o)}
  for(const [v,l] of Object.entries(types)){const o=document.createElement('option');o.value=v;o.textContent=l;sel.append(o)}
  sel.value=cur in types?cur:'';
  sel.onchange=async()=>{
    const v=Number(sel.value),label=types[sel.value];
    const ok=await ask({title:'Raumtyp von „'+name+'“ auf „'+label+'“ setzen?',body:['Name und Index des Raums werden unverändert mitgesendet.'],confirm:'Setzen'});
    if(ok)await post({action:'set_room_type',id:r.id,type:v},'Raumtyp');
    sel.value=cur in types?cur:'';
  };
  wrap.append(ic,sel);wrap.select=sel;
  return wrap;
}
let lastOrderSig='';
function buildRooms(){
  gRooms.replaceChildren();listEl.replaceChildren();roomEls.clear();
  const gf=document.createDocumentFragment(),lf=document.createDocumentFragment();
  const osig=orderSig();if(osig!==lastOrderSig){lastOrderSig=osig;orderOv.clear()}
  const ranks=orderRanks(data.rooms||[]);
  for(const r of visibleRooms()){
    const color=r.color||colorFor(r.id),b=r.bbox,name=r.name||('Raum '+r.id);
    const g=svg('g',{class:'room','data-id':r.id});
    const rect=svg('rect',{x:b[0],y:b[1],width:Math.max(1,b[2]-b[0]),height:Math.max(1,b[3]-b[1])});
    rect.style.setProperty('--c',color);
    const t=svg('text',{x:(b[0]+b[2])/2,y:(b[1]+b[3])/2});
    const title=svg('title',{});title.textContent=name+' (#'+r.id+')';
    g.append(title,rect,t);
    let dirG=null,floorSel=null,typeSel=null,typG=null;
    if(r.attrs&&r.attrs.type>0&&r.attrs.type<16){typG=svg('g',{class:'rtype'});const u=svg('use',{href:'#i-rt-'+r.attrs.type});typG.append(u);g.append(typG)}
    if(r.attrs&&r.attrs.floor==='Holz'&&(r.attrs.direction==='horizontal'||r.attrs.direction==='vertical')){
      dirG=svg('g',{class:'rdir'});
      const d='M-10 0h20M-10 0l3.5-3.5M-10 0l3.5 3.5M10 0l-3.5-3.5M10 0l-3.5 3.5';
      dirG.append(svg('path',{class:'halo',d}),svg('path',{class:'core',d}));
      const dt=svg('title',{});dt.textContent='Holzboden, Richtung '+r.attrs.direction;dirG.append(dt);
      dirG.dataset.v=r.attrs.direction==='vertical'?'1':'';
      g.append(dirG);
    }
    gf.append(g);
    const li=document.createElement('li');
    const btn=document.createElement('button');btn.type='button';btn.className='rbtn';btn.setAttribute('aria-pressed','false');btn.dataset.id=r.id;
    btn.style.setProperty('--c',color);
    btn.innerHTML='<span class="dot"></span><span class="rn"></span><span class="rid"></span>';
    const rn=btn.querySelector('.rn');
    if(ranks.has(r.id)){const o=document.createElement('span');o.className='ord';o.textContent=ranks.get(r.id)+'.';o.title='Position in der Reinigungsreihenfolge (aus dem Sortierwert der Karte abgeleitet)';rn.append(o)}
    rn.append(name);
    const sig=JSON.stringify((r.attrs||{}).cleanset);if(csSig.get(r.id)!==sig){csSig.set(r.id,sig);csPick.delete(r.id)}
    btn.querySelector('.rid').textContent='#'+r.id;
    btn.onclick=()=>toggle(r.id);
    const act=(kind,icon,label)=>{
      const b=document.createElement('button');b.type='button';b.className='btn sm quiet';b.dataset.act=kind;b.dataset.id=r.id;
      b.setAttribute('aria-label','„'+name+'“ '+label);b.title=label;b.innerHTML=ICON(icon);return b;
    };
    const ren=act('rename','edit','umbenennen');
    ren.onclick=()=>renameRoom(r.id);
    const hid=act('hide',r.hidden?'eye':'eye-off',r.hidden?'einblenden':'ausblenden');
    hid.onclick=()=>hideRoom(r.id,!r.hidden);
    if(r.hidden){btn.classList.add('is-hidden');btn.title='Raum ist ausgeblendet'}
    if(canOrder(r)){
      const gr=document.createElement('span');gr.className='rgrip';gr.textContent='⠿';gr.title='Ziehen, um die Reinigungsreihenfolge zu ändern';gr.setAttribute('role','img');gr.setAttribute('aria-label','Zum Umreihen ziehen');
      gr.onpointerdown=e=>startOrderDrag(e,li,r.id);
      const mk=(txt,lab,dir)=>{const b=document.createElement('button');b.type='button';b.className='btn sm quiet rmv';b.textContent=txt;b.setAttribute('aria-label','„'+name+'“ '+lab);b.title=lab;b.onclick=()=>moveRoom(r.id,dir);return b};
      const oc=document.createElement('div');oc.className='rord';
      oc.append(gr,mk('↑','in der Reihenfolge nach oben',-1),mk('↓','in der Reihenfolge nach unten',1));
      li.append(oc);
    }else li.classList.add('noord');
    {const hd=document.createElement('div');hd.className='rhead';hd.append(btn,hid,ren);li.append(hd)}
    const at=r.attrs||{},sets=(at.settings||[]).filter(x=>x.key!=='order'&&x.key!=='times'&&x.key!=='f');
    const chipKeys=['mode','suction','water'],rest=sets.filter(x=>!chipKeys.includes(x.key));
    {
      const d=document.createElement('div');d.className='rattr';
      {const ts=typeSelect(r,name);d.append(ts);typeSel=ts.select}
      const fs=floorSelect(r,name);d.append(fs);floorSel=fs;
      if(Array.isArray(at.cleanset))for(const k of ['times','mode','suction','wetness','route']){d.append(csControl(r,k,name));if(k==='mode'){const br=document.createElement('span');br.className='rbr';br.setAttribute('aria-hidden','true');d.append(br)}}
      if(rest.length){
        const dl=document.createElement('dl');
        for(const x of rest){
          const w=document.createElement('div'),k=document.createElement('dt'),v=document.createElement('dd');
          k.textContent=x.label;v.textContent=x.value;
          if(x.parts)v.title='Bitfeld '+x.raw+': Wischroute '+x.parts.route+', Wasserstufe '+x.parts.water+', Effekt-Zustand '+x.parts.effect+' (Bedeutung der Zahlen nicht belegt)';
          if(!x.sure){w.className='unsure';if(!w.title)w.title='Zuordnung noch nicht belegt'}
          w.append(k,v);dl.append(w);
        }
        d.append(dl);
      }
      li.append(d);
    }
    lf.append(li);
    roomEls.set(r.id,{r,g,t,btn,ren,li,dirG,flr:floorSel,typ:typeSel,typG,txt:null,on:false});
  }
  gRooms.append(gf);listEl.append(lf);mkSig='';
  renderLists();applySort();fitLabels();applyFilter();
}
function renderLists(){
  const n=data?visibleRooms().length:0;
  $('roomCount').textContent=n?'('+n+')':'';
  put($('roomEmpty'),'hidden',n>0);
  put($('roomFilter'),'hidden',n<=12);
  if(n<=12)$('roomFilter').value='';
  if(!data){
    gRooms.replaceChildren();listEl.replaceChildren();roomEls.clear();selected.clear();
    if(zoneMode||splitMode)setTool(null);
    applySelection();applyZoneUI();
  }
}
function fitLabels(){
  for(const e of roomEls.values()){
    const r=e.r,odd=rotA===90||rotA===270,w=(odd?(r.bbox[3]-r.bbox[1]):(r.bbox[2]-r.bbox[0]))/UL,h=(odd?(r.bbox[2]-r.bbox[0]):(r.bbox[3]-r.bbox[1]))/UL,name=r.name||('Raum '+r.id);
    let txt='';
    if(h>=16){
      const fit=Math.floor((w-8)/7.4);
      if(fit>=name.length)txt=name;
      else if(fit>=8)txt=name.slice(0,fit-1)+'…';
      else if(w>=String(r.id).length*8+10)txt=String(r.id);
    }
    if(txt!==e.txt){e.txt=txt;e.t.textContent=txt}
    {const tf=upr((r.bbox[0]+r.bbox[2])/2,(r.bbox[1]+r.bbox[3])/2);if(tf)e.t.setAttribute('transform',tf);else e.t.removeAttribute('transform')}
    if(e.typG){
      const show=w>=38&&h>=(txt?68:40),u=e.typG.firstChild;
      e.typG.style.display=show?'':'none';
      if(show){
        // Symbol liegt auf dem Bildschirm ueber dem Namen: Versatz in Kartenachsen zurueckrechnen, aufrecht gegendrehen
        const ra=rotA*Math.PI/180,off=txt?25*UL:0,cx=(r.bbox[0]+r.bbox[2])/2+off*Math.sin(ra),cy=(r.bbox[1]+r.bbox[3])/2-off*Math.cos(ra),sz=27*UL;
        u.setAttribute('x',cx-sz/2);u.setAttribute('y',cy-sz/2);u.setAttribute('width',sz);u.setAttribute('height',sz);
        const tf=upr(cx,cy);if(tf)u.setAttribute('transform',tf);else u.removeAttribute('transform');
      }
    }
    if(e.dirG){
      const show=w>=34&&h>=(txt?38:24);
      e.dirG.style.display=show?'':'none';
      if(show){
        const cx=(r.bbox[0]+r.bbox[2])/2,cy=(r.bbox[1]+r.bbox[3])/2+(txt?16:0)*UL;
        e.dirG.setAttribute('transform','translate('+cx+' '+cy+') scale('+UL+')'+(e.dirG.dataset.v?' rotate(90)':''));
      }
    }
  }
}
// Beschriftungen und Symbole bleiben aufrecht: um ihren Ankerpunkt gegendrehen
const upr=(x,y)=>rotA?'rotate('+rotA+' '+x+' '+y+')':null;
function layoutMap(){
  if(!data)return;
  const vw=viewport.clientWidth,vh=viewport.clientHeight;
  if(!vw||!vh)return;
  // Anzeige um rotA Grad gegen den Uhrzeigersinn gedreht (mapstr.angle); Bild und Overlay drehen
  // gemeinsam in #rotbox, die an den Roboter gesendeten Kartenkoordinaten bleiben unveraendert.
  const odd=rotA===90||rotA===270,dw=odd?data.height:data.width,dh=odd?data.width:data.height;
  const fit=Math.max(120,Math.min(vw-2,(vh-2)*dw/dh));
  const w=fit*zoomF,sc=w/dw;
  zoomer.style.width=w+'px';zoomer.style.aspectRatio=dw+' / '+dh;
  rotbox.style.width=(data.width*sc)+'px';rotbox.style.height=(data.height*sc)+'px';
  rotbox.style.transform='translate(-50%,-50%)'+(rotA?' rotate('+(-rotA)+'deg)':'');
  U=1/sc;
  // Schrift und Symbole: nicht kleiner als bei 1x, mit dem Zoom leicht wachsend (1x 1,0 / 3x 1,18 / 8x 1,37)
  UL=U*Math.pow(zoomF,.15);
  overlay.style.setProperty('--u',U);overlay.style.setProperty('--ul',UL);
  hatch.setAttribute('patternTransform','rotate(45) scale('+U+')');
  furnChk.setAttribute('patternTransform','scale('+U+')');
  zkey='';
  fitLabels();drawRobot();mkSig='';drawMarkers();
  if(data.rooms)render2();
}
function render2(){drawMarkers();if(drawZones())renderZoneList();drawDraft()}
function drawPath(){
  const p=data.path||[];
  const sig=p.length+':'+(p.length?p[p.length-1].join(','):'');
  if(sig===pathSig)return;pathSig=sig;
  pathLine.setAttribute('points',p.map(a=>a[0].toFixed(1)+','+a[1].toFixed(1)).join(' '));
}
const OBS_NAMES={base:'Basis',scale:'Waage',power_strip:'Steckerleiste',wire:'Kabel',toy:'Spielzeug',shoes:'Schuhe',sock:'Socke',permanent_stain:'Permanenter Fleck',trash_can:'Mülleimer',fabric:'Textilien',thread:'Kabel, Schnur, ...',stain:'Flüssige Flecken',fluid_stain:'Fleck',dried_stain:'Eingetrocknete Flecken',large_particle:'Große Partikel',pet:'Haustier',pet_supplies:'Haustierartikel',cleaning_tool:'Reinigungswerkzeuge',pen:'Stifte',obstacle:'Hindernis',fixed_furniture:'Festhaltende Möbel',unknown:'Hindernis'};
const OBS_ICONS=new Set(Object.keys(OBS_NAMES).filter(k=>k!=='unknown'));
const obsKind=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown+' (Typ '+o.code+')';
const obsTitle=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown;
const obsName=o=>obsKind(o)+(o.possibility?' ('+o.possibility+' %)':'');
// Nahe beieinander liegende Hindernisse (Abstand < 18 Bildschirm-Pixel) zu einem Marker zusammenfassen;
// beim Hineinzoomen trennen sie sich wieder.
function clusterObstacles(list,R){
  const n=list.length,par=list.map((_,i)=>i),find=i=>{while(par[i]!==i){par[i]=par[par[i]];i=par[i]}return i};
  for(let i=0;i<n;i++)for(let k=i+1;k<n;k++){
    if(Math.hypot(list[i].px-list[k].px,list[i].py-list[k].py)<R)par[find(i)]=find(k);
  }
  const groups=new Map();
  list.forEach((o,i)=>{const r=find(i);(groups.get(r)||groups.set(r,[]).get(r)).push(o)});
  return [...groups.values()].map(g=>{
    g.sort((a,b)=>(b.possibility||0)-(a.possibility||0));
    return {top:g[0],items:g,px:g.reduce((a,o)=>a+o.px,0)/g.length,py:g.reduce((a,o)=>a+o.py,0)/g.length};
  });
}
let mkSig='';
function drawMarkers(){
  const m=data&&data.markers;
  const sig=JSON.stringify([m,UL.toFixed(3)]);
  if(sig===mkSig)return;mkSig=sig;
  const kids=[];
  if(m){
    (m.carpets||[]).forEach(c=>{
      const g=svg('g',{class:'mk-carpet'}),pts=c.pts.map(p=>p[0].toFixed(1)+','+p[1].toFixed(1)).join(' ');
      g.append(svg('polygon',{class:'halo',points:pts}),svg('polygon',{class:'core',points:pts}));
      const t=svg('title',{});t.textContent='Teppich';g.append(t);kids.push(g);
    });
    (m.furniture||[]).forEach(f=>{
      // Belegt an einer echten Karte (funiture_info [.., breite, tiefe, .., x, y, .., winkel]):
      // Die Tiefe (f.h) liegt in Richtung des Winkels (Weltkoordinaten, y nach oben), die Breite
      // quer dazu. Winkel 90 = Tiefe entlang y (Hochformat, keine Drehung), Winkel 0 = Tiefe
      // entlang x (Querformat). Gedreht wird gegen den Uhrzeigersinn um 90 - Winkel, in SVG rotate(Winkel - 90);
      // die Position wird in mapview._furniture_center fuer diese Drehung um die obere linke Ecke angepasst.
      // Drehrichtung bei Winkeln ausser 0/90/180/270 ist Annahme.
      const g=svg('g',{class:'mk-furn',transform:'translate('+f.px+' '+f.py+') rotate('+(f.a-90)+')'});
      const w=Math.max(f.w,4*U),h=Math.max(f.h,4*U),rx=Math.min(3*U,w/4,h/4);
      g.append(svg('rect',{x:-w/2,y:-h/2,width:w,height:h,rx}),svg('rect',{class:'chk',x:-w/2,y:-h/2,width:w,height:h,rx}));
      const t=svg('title',{});t.textContent='Möbel (Typ '+f.type+', '+f.rw+' x '+f.rh+' mm, '+f.a+'°)';g.append(t);kids.push(g);
    });
    if(m.charger){
      const g=hit('mk-charger','charger','Ladestation',m.charger.px,m.charger.py);
      g.append(svg('circle',{r:11}),svg('path',{d:'M1.5 -7.5-4.5 1h4l-1 6.5 6-8.5h-4z'}));
      kids.push(g);
    }
    (m.points||[]).forEach((p,i)=>{
      const g=hit('mk-pt','pt'+i,'Zielpunkt',p.px,p.py);
      g.append(svg('circle',{class:'halo',r:8}),svg('circle',{class:'ring',r:8}),svg('circle',{class:'dot',r:2.5}));
      kids.push(g);
    });
    clusterObstacles(m.obstacles||[],18*U).forEach(c=>{
      const n=c.items.length,top=c.top;
      const name=n>1?obsName(top)+' und '+(n-1)+' weitere: '+c.items.slice(1).map(obsKind).join(', '):obsName(top);
      const g=hit('mk-obs','obs'+Math.round(c.px)+'_'+Math.round(c.py),name,c.px,c.py);
      g.dataset.name=obsName(top)+(n>1?' + '+(n-1)+' weitere':'');
      g.dataset.l1=obsTitle(top)+(n>1?' + '+(n-1)+' weitere':'');
      g.dataset.l2='Typ: '+top.code+(top.possibility?' ('+top.possibility+' %)':'');
      const icon=OBS_ICONS.has(top.type)?top.type:'unknown';
      g.append(svg('circle',{r:11}));
      const u=svg('use',{href:'#i-ob-'+icon,x:-8,y:-8,width:16,height:16});g.append(u);
      if(n>1){g.append(svg('circle',{class:'bd',cx:9,cy:-9,r:6}));const t=svg('text',{class:'cnt',x:9,y:-9});t.textContent=String(n);g.append(t)}
      kids.push(g);
    });
  }
  if(mkSel&&mkLabel){
    const L=mkLabel.lines,ra=rotA*Math.PI/180,off=(18+(L.length-1)*11)*UL,lx=mkLabel.px+off*Math.sin(ra),ly=mkLabel.py-off*Math.cos(ra);
    const tx=svg('text',{class:'mk-label',x:lx,y:ly});{const tf=upr(lx,ly);if(tf)tx.setAttribute('transform',tf)}
    L.forEach((line,i)=>{const ts=svg('tspan',{x:lx,dy:i?'1.25em':(-0.6*(L.length-1))+'em'});ts.textContent=line;tx.append(ts)});
    kids.push(tx);
  }
  gMarkers.replaceChildren(...kids);
  const has={charger:!!(m&&m.charger),carpet:!!(m&&(m.carpets||[]).length),furn:!!(m&&(m.furniture||[]).length),pt:!!(m&&(m.points||[]).length),obs:!!(m&&(m.obstacles||[]).length),dir:!!document.querySelector('#gRooms .rdir')};
  let any=false;
  document.querySelectorAll('#mklegend [data-mk]').forEach(b=>{const h=!has[b.dataset.mk];b.hidden=h;if(!h)any=true});
  $('mklegend').hidden=!any;
}
// Marker mit Beschriftung bei Tippen/Fokus
let mkSel=null,mkLabel=null;
function hit(cls,key,name,px,py){
  const g=svg('g',{class:cls+' mk-hit',transform:'translate('+px+' '+py+') scale('+UL+')'+(rotA?' rotate('+rotA+')':''),tabindex:'0',role:'button','aria-label':name,'data-k':key});
  g.dataset.name=name;g.dataset.px=px;g.dataset.py=py;
  return g;
}
function mkToggle(g){
  const k=g.dataset.k;
  if(mkSel===k){mkSel=mkLabel=null}else{mkSel=k;mkLabel={lines:g.dataset.l1?[g.dataset.l1,g.dataset.l2]:[g.dataset.name],px:+g.dataset.px,py:+g.dataset.py}}
  mkSig='';drawMarkers();
}
function mkClear(){if(mkSel){mkSel=mkLabel=null;mkSig='';drawMarkers()}}
gMarkers.addEventListener('click',ev=>{const g=ev.target.closest&&ev.target.closest('.mk-hit');if(g){ev.stopPropagation();mkToggle(g)}});
gMarkers.addEventListener('keydown',ev=>{
  const g=ev.target.closest&&ev.target.closest('.mk-hit');
  if(g&&(ev.key==='Enter'||ev.key===' ')){ev.preventDefault();mkToggle(g);const k=mkSel||g.dataset.k;const n=gMarkers.querySelector('[data-k="'+k+'"]');if(n)n.focus()}
  else if(ev.key==='Escape'&&mkSel){mkClear()}
});
overlay.addEventListener('pointerdown',ev=>{if(!(ev.target.closest&&ev.target.closest('.mk-hit')))mkClear()});
let mkOff=new Set();try{mkOff=new Set(JSON.parse(localStorage.getItem('dl-mk-off')||'[]'))}catch(e){}
function mkApply(){
  document.querySelectorAll('#mklegend [data-mk]').forEach(b=>{
    const k=b.dataset.mk,on=!mkOff.has(k);
    b.setAttribute('aria-pressed',on);overlay.classList.toggle('hide-'+k,!on);
  });
}
document.querySelectorAll('#mklegend [data-mk]').forEach(b=>b.onclick=()=>{
  const k=b.dataset.mk;mkOff.has(k)?mkOff.delete(k):mkOff.add(k);
  try{localStorage.setItem('dl-mk-off',JSON.stringify([...mkOff]))}catch(e){}
  mkApply();
});
mkApply();
function drawRobot(){
  const r=data&&data.robot;
  if(!r){gRobot.style.display='none';return}
  gRobot.style.display='';
  const tf='translate('+r.px+' '+r.py+') rotate('+(-r.a)+') scale('+UL+')';
  if(gRobot.getAttribute('transform')!==tf)gRobot.setAttribute('transform',tf);
  gRobot.classList.toggle('active',robotActive());
}
// Waehrend der Reinigung die Position schneller (1,5 s) nachfuehren als die ganze Karte (5 s).
const robotActive=()=>!!robotState&&(robotState.ha_state==='cleaning'||robotState.ha_state==='returning');
poll(async()=>{
  if(!data||!robotActive())return;
  const r=await j('api/robot?t='+Date.now()+'&view='+data.view);
  if(!r.ok||r.map_id!==data.map_id)return;
  data.robot=r.robot;data.path=r.path;drawPath();drawRobot();
},()=>robotActive()?1500:5000,true);
function drawZones(){
  const key=JSON.stringify([zones,cleanZones,editRef,UL.toFixed(3)]);
  if(key===zkey)return false;zkey=key;
  const kids=[];
  const rectZone=(a,kind,i)=>{
    const p=toPx(a[0],a[1]),q=toPx(a[2],a[3]),g=svg('g',{class:'zone z-'+kind+(isEdit(kind,i)?' editing':'')});
    const x=Math.min(p[0],q[0]),y=Math.min(p[1],q[1]),w=Math.max(.5,Math.abs(q[0]-p[0])),h=Math.max(.5,Math.abs(q[1]-p[1]));
    g.append(svg('rect',{x,y,width:w,height:h}));
    const label=ZONE_NAMES[kind]+' '+(i+1);
    const odd=rotA===90||rotA===270,sw=odd?h:w,sh=odd?w:h;
    if(sw/UL>=label.length*6.6+8&&sh/UL>=18){
      // Beschriftung am oberen Rand der Zone, wie sie auf dem Bildschirm erscheint (aufrecht)
      const ra=rotA*Math.PI/180,d=sh/2-11*UL,lx=x+w/2+d*Math.sin(ra),ly=y+h/2-d*Math.cos(ra);
      const t=svg('text',{x:lx,y:ly});{const tf=upr(lx,ly);if(tf)t.setAttribute('transform',tf)}
      t.textContent=label;g.append(t);
    }
    kids.push(g);
  };
  zones.rect.forEach((a,i)=>rectZone(a,'nogo',i));
  zones.mop.forEach((a,i)=>rectZone(a,'nomop',i));
  cleanZones.forEach((a,i)=>rectZone(a,'clean',i));
  zones.line.forEach((l,i)=>{
    const p=toPx(l[0],l[1]),q=toPx(l[2],l[3]),g=svg('g',{class:'zone z-wall'+(isEdit('wall',i)?' editing':'')});
    const at={x1:p[0],y1:p[1],x2:q[0],y2:q[1]};
    g.append(svg('line',Object.assign({class:'halo'},at)),svg('line',Object.assign({class:'core'},at)));
    kids.push(g);
  });
  gZones.replaceChildren(...kids);
  drawHandles();
  return true;
}
function drawDraft(){
  const drawing=!!(zoneMode||splitMode),pts=splitMode?splitPts:[];
  const kbd=drawing&&kbdMode&&cursor&&document.activeElement===overlay;
  const tip=kbd?cursor:mouse,kids=[];
  if(drawing&&pts.length){
    const a=pts[0],b=pts.length>1?pts[1]:tip;
    kids.push(svg('circle',{class:'dr-pt',cx:a[0],cy:a[1],r:4*U}));
    if(b){
      kids.push(svg('line',{class:'dr',x1:a[0],y1:a[1],x2:b[0],y2:b[1]}));
    }
  }
  if(kbd){const L=9*U;kids.push(svg('line',{class:'cross',x1:cursor[0]-L,y1:cursor[1],x2:cursor[0]+L,y2:cursor[1]}),svg('line',{class:'cross',x1:cursor[0],y1:cursor[1]-L,x2:cursor[0],y2:cursor[1]+L}))}
  gDraft.replaceChildren(...kids);
}
let raf=0;
function draftSoon(){if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawDraft()})}

// ---- Auswahl und Zustand der Bedienelemente
function toggle(id){
  if(splitMode)setTool(null);
  if(selected.has(id))selected.delete(id);else selected.add(id);
  applySelection();
}
function applySelection(){
  const n=selected.size,off=inflight;
  for(const [id,e] of roomEls){
    const on=selected.has(id);
    if(on!==e.on){e.on=on;e.g.classList.toggle('sel',on);e.btn.setAttribute('aria-pressed',on)}
  }
  put($('merge'),'disabled',off||!data||n!==2);
  put($('clean'),'disabled',off||!data||n===0);
  for(const e of roomEls.values()){put(e.ren,'disabled',off);if(e.flr)put(e.flr,'disabled',off);if(e.typ)put(e.typ,'disabled',off)}
  put($('split'),'disabled',off||!data||(n!==1&&!splitMode));
  attr($('split'),'aria-pressed',splitMode);
  let tool='';
  if(splitMode)tool='Raum teilen: Linie ziehen oder '+(splitPts.length?'zweiten':'ersten')+' Punkt der Linie anklicken ('+(splitPts.length+1)+'/2).';
  const zoneTool=!!zoneMode;
  if(data||tool)setText($('maphint'),tool||(n?plural(n,'Raum','Räume')+' ausgewählt':'Räume antippen, um sie auszuwählen'));
  put($('toolCancel'),'hidden',!tool&&!zoneTool);
  setText(hint,splitMode?'Teilen aktiv: eine Linie quer durch „'+roomName(splitRoom)+'“ ziehen.'
    :n===0?'Räume auf der Karte oder in der Liste auswählen.'
    :n===1?'Ein Raum ausgewählt: reinigen oder teilen. Zusammenführen geht nur mit genau zwei Räumen.'
    :n===2?'Zwei Räume ausgewählt: reinigen oder zusammenführen.'
    :plural(n,'Raum','Räume')+' ausgewählt: reinigen. Teilen geht nur mit einem, Zusammenführen mit genau zwei Räumen.');
}
function applyZoneUI(){
  document.querySelectorAll('button[data-zone]').forEach(b=>attr(b,'aria-pressed',b.dataset.zone===zoneMode));
  const nz=zones.rect.length+zones.mop.length+zones.line.length;
  put($('zoneClean'),'disabled',inflight||cleanZones.length===0);
  setText($('zoneClean'),'Bereich reinigen'+(cleanZones.length?' ('+cleanZones.length+')':''));
  put($('zoneSave'),'disabled',inflight||!data);
  $('zoneSave').classList.toggle('primary',zonesDirty);
  put($('zoneClear'),'disabled',inflight||(nz===0&&cleanZones.length===0));
  const zh=$('zonehint');
  if(zoneMode){
    const key=zoneMode+'|'+zoneToolHint();
    if(zh.dataset.k!==key){zh.dataset.k=key;const b=document.createElement('strong'),t=zoneToolHint();b.textContent=ZONE_NAMES[zoneMode];zh.replaceChildren(b,document.createElement('br'),document.createTextNode(t))}
  }else{delete zh.dataset.k;setText(zh,editRef?'Bearbeiten: Griffpunkte ziehen, mit dem Häkchen in der Liste beenden.'
    :zonesDirty?'Es gibt Änderungen, die noch nicht an den Roboter gesendet wurden.':'Die Zonen entsprechen dem Stand des Roboters.')}
  put($('zoneEmpty'),'hidden',nz+cleanZones.length>0);
}
function renderZoneList(){
  const items=[];
  const mk=(kind,list,i)=>{
    const li=document.createElement('li');
    const sw=document.createElement('span');sw.className='sw sw-'+kind;
    const t=document.createElement('span');t.className='zl';
    const label=ZONE_NAMES[kind]+' '+(i+1);
    const ed=isEdit(kind,i);
    t.textContent=label+(kind==='clean'?' (nur für diese Reinigung)':'');
    const e=document.createElement('button');e.type='button';e.className='btn sm quiet'+(ed?' primary':'');
    e.setAttribute('aria-label',label+(ed?' fertig, Bearbeiten beenden':' bearbeiten'));e.setAttribute('aria-pressed',ed);
    e.innerHTML=ICON(ed?'check':'edit');
    e.onclick=()=>{zd.cancel();editRef=ed?null:{k:kind,i};zoneRedraw();renderZoneList()};
    const b=document.createElement('button');b.type='button';b.className='btn sm quiet';
    b.setAttribute('aria-label',label+' entfernen');b.innerHTML=ICON('trash');
    b.onclick=()=>{
      zd.cancel();
      if(editRef&&editRef.k===kind){if(editRef.i===i)editRef=null;else if(editRef.i>i)editRef={k:kind,i:editRef.i-1}}
      list.splice(i,1);if(kind!=='clean')zonesDirty=true;zkey='';render2();renderZoneList();applyZoneUI()};
    li.append(sw,t,e,b);items.push(li);
  };
  zones.rect.forEach((_,i)=>mk('nogo',zones.rect,i));
  zones.mop.forEach((_,i)=>mk('nomop',zones.mop,i));
  zones.line.forEach((_,i)=>mk('wall',zones.line,i));
  cleanZones.forEach((_,i)=>mk('clean',cleanZones,i));
  $('zonelist').replaceChildren(...items);
}
function applyFilter(){
  const q=$('roomFilter').value.trim().toLowerCase();
  for(const e of roomEls.values()){const name=(e.r.name||'Raum '+e.r.id).toLowerCase();e.li.hidden=!!q&&!name.includes(q)&&!('#'+e.r.id).includes(q)}
}
$('roomFilter').oninput=applyFilter;
$('selAll').onclick=()=>{for(const [id,e] of roomEls)if(!e.li.hidden&&!e.r.hidden)selected.add(id);applySelection()};
$('selNone').onclick=()=>{selected.clear();if(splitMode)setTool(null);applySelection()};

/*ZD-BEGIN*/
// Zeichen-Steuerung fuer Zonen und Waende (reine Logik, ohne DOM). Koordinaten in SVG-Pixeln (px),
// Bildschirmpunkte (scr) nur fuer Schwellen und Doppelklick. env liefert die Anbindung an die Listen.
const ZD_DRAG_PX=6,ZD_DBL_MS=400,ZD_DBL_PX=14;
function zdCreate(env){
  const s={kind:null,phase:'idle',ref:null,a:null,downScr:null,last:null};
  const dist=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
  function startPending(a){s.a=a;s.ref=env.create(s.kind,a,env.defaultEnd(s.kind,a));s.phase='armed';env.edit(s.ref)}
  function dropPending(){if(s.ref!=null)env.drop(s.ref);s.ref=null}
  function commit(pt,t,scr){
    if(dist(s.a,pt)<env.minLen){pt=env.defaultEnd(s.kind,s.a)}
    env.move(s.ref,s.a,pt);env.edit(s.ref);
    s.last={t,scr,ref:s.ref};
    if(s.kind==='wall'){startPending(pt)}else{s.ref=null;s.phase='idle'}
    env.changed();
  }
  return {
    state:s,
    reset(){s.phase='idle';s.ref=null;s.last=null},
    setTool(kind){this.cancel();s.kind=kind;s.last=null},
    // Zeichnen beenden: ein unfertiges Wandsegment wird verworfen, ein Rechteck mit Standardgroesse bleibt
    cancel(){
      const wall=s.kind==='wall',pend=s.phase==='drag'||wall&&(s.phase==='armed'||s.phase==='armedDown');
      if(pend){dropPending();if(wall&&s.last)env.edit(s.last.ref)}
      s.phase='idle';s.ref=null;s.last=null;env.changed();
    },
    // Rechtsklick/Escape beim Wandzeichnen: nur das laufende, unfertige Segment verwerfen, fertige bleiben.
    // Liefert true, wenn etwas verworfen wurde (Flaechen behalten ihre Standardgroesse).
    cancelPending(){
      if(s.kind!=='wall'||!(s.phase==='drag'||s.phase==='armed'||s.phase==='armedDown'))return false;
      dropPending();
      if(s.last)env.edit(s.last.ref);
      s.phase='idle';s.ref=null;s.last=null;env.changed();
      return true;
    },
    // Geste abbrechen (z. B. zweiter Finger): bereits gesetzte Elemente bleiben
    abort(){
      if(s.phase==='down')s.phase='idle';
      else if(s.phase==='drag'){dropPending();s.phase='idle'}
      else if(s.phase==='armedDown')s.phase='armed';
      env.changed();
    },
    down(pt,scr,t){
      if(!s.kind)return;
      if(s.phase==='armed'){
        const l=s.last;
        if(s.kind==='wall'&&l&&t-l.t<ZD_DBL_MS&&dist(scr,l.scr)<ZD_DBL_PX){
          dropPending();env.edit(l.ref);s.phase='idle';s.last=null;env.changed();return;
        }
        s.phase='armedDown';s.downScr=scr;return;
      }
      s.phase='down';s.a=pt;s.downScr=scr;
    },
    move(pt,scr){
      if(s.phase==='down'&&dist(scr,s.downScr)>ZD_DRAG_PX){
        s.ref=env.create(s.kind,s.a,pt);s.phase='drag';env.edit(s.ref);env.changed();
      }else if(s.phase==='drag'||s.phase==='armed'||s.phase==='armedDown'){env.move(s.ref,s.a,pt);env.changed()}
    },
    up(pt,scr,t){
      if(s.phase==='down'){startPending(s.a);env.changed()}
      else if(s.phase==='drag'||s.phase==='armedDown')commit(pt,t,scr);
    }
  };
}
// Griffe eines Elements [x1,y1,x2,y2] in Kartenkoordinaten; Rechteck: vier Ecken, Wand: zwei Enden
function zdHandles(arr,isRect){
  const h=[{id:'p1',x:arr[0],y:arr[1]},{id:'p2',x:arr[2],y:arr[3]}];
  if(isRect)h.push({id:'c3',x:arr[0],y:arr[3]},{id:'c4',x:arr[2],y:arr[1]});
  return h;
}
function zdMoveHandle(arr,id,x,y){
  const r=arr.slice(0,4);
  if(id==='p1'){r[0]=x;r[1]=y}else if(id==='p2'){r[2]=x;r[3]=y}
  else if(id==='c3'){r[0]=x;r[3]=y}else if(id==='c4'){r[2]=x;r[1]=y}
  return r;
}
// Standardende bei einfachem Klick: size Pixel nach rechts (Wand) bzw. rechts unten (Flaeche), am Rand gespiegelt
function zdDefaultEnd(kind,a,size,w,h){
  const dx=a[0]+size<=w?size:-size;
  if(kind==='wall')return [a[0]+dx,a[1]];
  const dy=a[1]+size<=h?size:-size;
  return [a[0]+dx,a[1]+dy];
}
/*ZD-END*/

// ---- Zonen zeichnen und bearbeiten (Anbindung der Zeichen-Steuerung an die Listen)
const ZLIST={nogo:()=>zones.rect,nomop:()=>zones.mop,wall:()=>zones.line,clean:()=>cleanZones};
const isEdit=(k,i)=>!!editRef&&editRef.k===k&&editRef.i===i;
const zdEnv={
  minLen:3,
  create(k,a,b){const l=ZLIST[k]();l.push(toMap(a[0],a[1]).concat(toMap(b[0],b[1])));if(k!=='clean')zonesDirty=true;return {k,i:l.length-1}},
  move(r,a,b){ZLIST[r.k]()[r.i]=toMap(a[0],a[1]).concat(toMap(b[0],b[1]));if(r.k!=='clean')zonesDirty=true},
  drop(r){ZLIST[r.k]().splice(r.i,1);if(isEdit(r.k,r.i))editRef=null;if(r.k!=='clean')zonesDirty=true},
  edit(r){editRef=r},
  defaultEnd(k,a){return zdDefaultEnd(k,a,1000/data.grid,data.width,data.height)},
  changed(){zoneRedraw()}
};
const zd=zdCreate(zdEnv);
let zraf=0,lsig='';
function zoneRedraw(){
  if(zraf)return;
  zraf=requestAnimationFrame(()=>{
    zraf=0;zkey='';drawZones();drawDraft();
    const sg=JSON.stringify([zones.rect.length,zones.mop.length,zones.line.length,cleanZones.length,editRef]);
    if(sg!==lsig){lsig=sg;renderZoneList()}
    applyZoneUI();
  });
}
function zoneToolHint(){
  const w=zoneMode==='wall',ph=zd.state.phase;
  if(ph==='armed')return w?'Klicken setzt das Ende der Wand und beginnt die nächste, Doppelklick beendet, Rechtsklick oder Escape verwirft das offene Segment.':'Klicken setzt die gegenüberliegende Ecke.';
  return w?'Ziehen oder zweimal klicken, um eine Wand zu zeichnen. Weiterklicken setzt einen Linienzug fort.':'Ziehen oder zweimal klicken, um die Fläche aufzuspannen.';
}
// Zeichnen ist beendet: Bearbeiten (Griffpunkte) endet, unfertiges Wandsegment wird verworfen
function finishEdit(){zd.cancel();editRef=null;zkey='';render2();renderZoneList();applyZoneUI()}
let hd=null;
function drawHandles(){
  if(!editRef||!data){gEdit.replaceChildren();return}
  const arr=ZLIST[editRef.k]()[editRef.i];
  if(!arr){editRef=null;gEdit.replaceChildren();return}
  gEdit.classList.toggle('nohit',zd.state.phase!=='idle');
  const kids=[];
  for(const h of zdHandles(arr,editRef.k!=='wall')){
    const q=toPx(h.x,h.y);
    const hit=svg('circle',{class:'hit'+(hd&&hd.id===h.id?' on':''),cx:q[0],cy:q[1],r:16*U}),vis=svg('circle',{class:'hd',cx:q[0],cy:q[1],r:6*U});
    hit.addEventListener('pointerdown',ev=>startHandle(ev,h.id));
    kids.push(hit,vis);
  }
  gEdit.replaceChildren(...kids);
}
function startHandle(ev,id){
  if(ev.button!==0||hd||zd.state.phase!=='idle')return;
  ev.preventDefault();ev.stopPropagation();
  hd={id,pid:ev.pointerId};
  window.addEventListener('pointermove',moveHandle);
  window.addEventListener('pointerup',endHandle);window.addEventListener('pointercancel',endHandle);
  zkey='';drawZones();
}
function moveHandle(ev){
  if(!hd||ev.pointerId!==hd.pid||!editRef)return;
  ev.preventDefault();
  const l=ZLIST[editRef.k](),m=toMap(...svgPt(ev));
  l[editRef.i]=zdMoveHandle(l[editRef.i],hd.id,m[0],m[1]);
  if(editRef.k!=='clean')zonesDirty=true;
  zoneRedraw();
}
function endHandle(ev){
  if(!hd||ev.pointerId!==hd.pid)return;
  hd=null;
  window.removeEventListener('pointermove',moveHandle);
  window.removeEventListener('pointerup',endHandle);window.removeEventListener('pointercancel',endHandle);
  zkey='';drawZones();applyZoneUI();
}

// ---- Zeichenwerkzeuge (Teilen, Zonen)
function setTool(kind,viaKeyboard,id){
  splitPts=[];
  splitMode=kind==='split';splitRoom=splitMode?id:null;zoneMode=kind&&kind!=='split'?kind:null;
  zd.setTool(zoneMode);
  const drawing=!!kind;
  overlay.classList.toggle('drawing',drawing);
  overlay.tabIndex=drawing?0:-1;
  overlay.setAttribute('role',drawing?'application':'img');
  overlay.setAttribute('aria-label',drawing?'Zeichenfläche. Pfeiltasten bewegen den Punkt, Umschalt plus Pfeiltasten springen weiter, Eingabetaste setzt ihn, Escape oder Rechtsklick verwirft das offene Segment.':'Räume und Zonen auf der Karte');
  if(drawing&&data){
    if(!cursor)cursor=[data.width/2,data.height/2];
    if(viaKeyboard){kbdMode=true;overlay.focus({preventScroll:true})}else kbdMode=false;
  }
  applySelection();applyZoneUI();drawDraft();
}
$('toolCancel').onclick=()=>setTool(null);
// Escape: erst ein unfertiges Segment verwerfen (fertige bleiben), erst ohne offenes Segment das Werkzeug beenden
document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||!(zoneMode||splitMode)||$('dlg').open)return;
  if(zoneMode&&zd.cancelPending()){e.preventDefault();return}
  setTool(null);
});
// Rechtsklick beim Zeichnen: wie Escape, ohne Kontextmenue
overlay.addEventListener('contextmenu',ev=>{
  if(!zoneMode)return;
  ev.preventDefault();
  zd.cancelPending();
});
function placePoint(px,py){
  if(splitMode&&splitRoom!=null){
    splitPts.push([px,py]);
    if(splitPts.length===2){confirmSplit();return}
  }
  applySelection();applyZoneUI();drawDraft();
}
async function confirmSplit(){
  const id=splitRoom,A=toMap(splitPts[0][0],splitPts[0][1]),B=toMap(splitPts[1][0],splitPts[1][1]);
  drawDraft();
  if(Math.hypot(B[0]-A[0],B[1]-A[1])<2*data.grid){splitPts=[];toast('Punkte zu dicht beieinander.','Bitte erneut setzen.','warn');applySelection();drawDraft();return}
  const ok=await ask({title:'Raum teilen?',body:['„'+roomName(id)+'“ (#'+id+') wird entlang der gezeichneten Linie in zwei Räume geteilt.','Die Karte wird auf dem Roboter geändert und lässt sich nicht einfach zurücknehmen.'],confirm:'Raum teilen',danger:true});
  splitPts=[];
  if(ok){splitMode=false;setTool(null);post({action:'split',id,line:[A[0],A[1],B[0],B[1]]},'Teilen')}
  else{toast('Teilen abgebrochen.','Die Linie wurde verworfen.','info');applySelection();drawDraft()}
}
let sd=null,sdSkip=false;
overlay.addEventListener('click',ev=>{
  if(!data||zoneMode)return;
  if(sdSkip){sdSkip=false;return}
  if(!splitMode){
    if(ev.target.closest&&ev.target.closest('.mk-hit'))return;
    const g=ev.target.closest&&ev.target.closest('g.room');
    if(g)toggle(Number(g.dataset.id));
    return;
  }
  const p=svgPt(ev);placePoint(p[0],p[1]);
});
const scr=ev=>[ev.clientX,ev.clientY];
overlay.addEventListener('pointerdown',ev=>{
  kbdMode=false;sdSkip=false;
  if(data&&splitMode&&splitRoom!=null&&ev.isPrimary&&ev.button===0&&!(ev.pointerType==='touch'&&tp.size>0)){
    sd={a:svgPt(ev),s:scr(ev),drag:false};
    try{overlay.setPointerCapture(ev.pointerId)}catch(e){}
  }
  if(!data||!zoneMode||hd)return;
  if(ev.pointerType==='touch'&&tp.size>0){zd.abort();return}
  if(ev.button!==0||!ev.isPrimary)return;
  try{overlay.setPointerCapture(ev.pointerId)}catch(e){}
  zd.down(svgPt(ev),scr(ev),ev.timeStamp);
});
overlay.addEventListener('pointermove',ev=>{
  if(!data||!(zoneMode||splitMode))return;
  if(sd&&ev.isPrimary){
    if(!sd.drag&&Math.hypot(ev.clientX-sd.s[0],ev.clientY-sd.s[1])>6){sd.drag=true;splitPts=[sd.a]}
    if(sd.drag){mouse=svgPt(ev);cursor=mouse.slice();kbdMode=false;if(ev.pointerType==='touch')ev.preventDefault();applySelection();draftSoon();return}
  }
  if(zoneMode&&!hd&&(ev.pointerType!=='touch'||zd.state.phase!=='idle')){zd.move(svgPt(ev),scr(ev));if(ev.pointerType==='touch')ev.preventDefault()}
  if(ev.pointerType==='touch')return;
  kbdMode=false;mouse=svgPt(ev);cursor=mouse.slice();draftSoon();
});
overlay.addEventListener('pointerup',ev=>{
  if(sd&&ev.isPrimary){
    const d=sd;sd=null;
    if(d.drag){sdSkip=true;splitPts=[d.a,svgPt(ev)];mouse=null;confirmSplit();return}
  }
  if(!data||!zoneMode||hd||!ev.isPrimary)return;
  zd.up(svgPt(ev),scr(ev),ev.timeStamp);
});
overlay.addEventListener('pointercancel',()=>{sd=null;zd.abort()});
overlay.addEventListener('pointerleave',()=>{mouse=null;draftSoon()});
overlay.addEventListener('keydown',ev=>{
  if(!data||!(zoneMode||splitMode)||!cursor)return;
  if(ev.key.startsWith('Arrow')||ev.key==='Enter'||ev.key===' ')kbdMode=true;
  const step=data.width/(ev.shiftKey?20:100);
  if(ev.key==='ArrowLeft')cursor[0]-=step;else if(ev.key==='ArrowRight')cursor[0]+=step;
  else if(ev.key==='ArrowUp')cursor[1]-=step;else if(ev.key==='ArrowDown')cursor[1]+=step;
  else if(ev.key==='Enter'||ev.key===' '){
    ev.preventDefault();
    if(zoneMode){const t=performance.now();zd.down(cursor.slice(),cursor.slice(),t);zd.up(cursor.slice(),cursor.slice(),t)}
    else placePoint(cursor[0],cursor[1]);
    return;
  }
  else return;
  ev.preventDefault();
  cursor[0]=Math.max(0,Math.min(data.width,cursor[0]));cursor[1]=Math.max(0,Math.min(data.height,cursor[1]));
  if(zoneMode&&zd.state.phase==='armed')zd.move(cursor.slice(),cursor.slice());
  drawDraft();
});
overlay.addEventListener('focus',drawDraft);overlay.addEventListener('blur',drawDraft);

// ---- Zoom: stufenlos 1x..8x, Fokuspunkt bleibt unter Finger bzw. Zeiger
function zoomUi(){
  $('zoomReset').textContent=(Math.round(zoomF*10)/10)+'×';
  $('zoomOut').disabled=zoomF<=1.001;$('zoomIn').disabled=zoomF>=ZMAX-.001;
}
// Kartenanteil (mx,my) unter dem Bildschirmpunkt (cx,cy) halten, nachdem sich der Faktor aendert
function zoomAnchor(f,mx,my,cx,cy){
  f=Math.max(1,Math.min(ZMAX,f));
  if(Math.abs(f-zoomF)>1e-4){zoomF=f;layoutMap();zoomUi()}
  const r=zoomer.getBoundingClientRect();
  viewport.scrollLeft+=r.left+mx*r.width-cx;viewport.scrollTop+=r.top+my*r.height-cy;
}
function fracAt(cx,cy){const r=zoomer.getBoundingClientRect();return [(cx-r.left)/r.width,(cy-r.top)/r.height]}
function zoomAbout(f,cx,cy){const m=fracAt(cx,cy);zoomAnchor(f,m[0],m[1],cx,cy)}
function zoomCentre(f){const r=viewport.getBoundingClientRect();zoomAbout(f,r.left+r.width/2,r.top+r.height/2)}
$('zoomIn').onclick=()=>zoomCentre(ZOOMS.find(z=>z>zoomF*1.01)||ZMAX);
$('zoomOut').onclick=()=>zoomCentre([...ZOOMS].reverse().find(z=>z<zoomF/1.01)||1);
$('zoomReset').onclick=()=>zoomCentre(1);
$('zoomOut').disabled=true;
// Strg/Cmd + Mausrad und Trackpad-Pinch (kommt als Strg+Rad); normales Rad scrollt weiter
viewport.addEventListener('wheel',ev=>{
  if(!data||!(ev.ctrlKey||ev.metaKey))return;
  ev.preventDefault();
  const dy=Math.max(-50,Math.min(50,ev.deltaMode===1?ev.deltaY*16:ev.deltaY));
  zoomAbout(zoomF*Math.exp(-dy*.008),ev.clientX,ev.clientY);
},{passive:false});
// Touch: ein Finger scrollt die Seite (Tippen bleibt Tippen), zwei Finger zoomen und verschieben,
// Doppeltippen setzt auf 1x zurueck (nicht beim Zeichnen: dort sind es zwei Punkte)
let vel=0,flingRaf=0,lastTap=null,lastMove=0;
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
function pageScroll(dy,t){
  cancelAnimationFrame(flingRaf);
  document.scrollingElement.scrollTop-=dy;
  const dt=Math.max(1,t-lastMove);vel=lastMove&&dt<80?.6*vel+.4*(dy/dt):0;lastMove=t;
}
function pageFling(){
  lastMove=0;if(reduced.matches||Math.abs(vel)<.15){vel=0;return}
  let last=performance.now();
  const step=now=>{const dt=Math.min(40,now-last);last=now;document.scrollingElement.scrollTop-=vel*dt;vel*=Math.pow(.95,dt/16);
    if(Math.abs(vel)>.03)flingRaf=requestAnimationFrame(step);else vel=0};
  flingRaf=requestAnimationFrame(step);
}
function doubleTap(x,y){
  const n=performance.now();
  if(lastTap&&n-lastTap.t<320&&Math.hypot(x-lastTap.x,y-lastTap.y)<30){
    lastTap=null;
    if(!(zoneMode||splitMode)&&zoomF>1.001){noClick=true;zoomCentre(1)}
    return;
  }
  lastTap={t:n,x,y};
}
const tp=new Map();let tg=null,noClick=false;
const tmid=()=>{const a=[...tp.values()];return a.length<2?null:{x:(a[0].x+a[1].x)/2,y:(a[0].y+a[1].y)/2,d:Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y)||1}};
function tgStart(){
  const m=tmid();
  if(m){const f=fracAt(m.x,m.y);tg={k:2,d:m.d,f0:zoomF,mx:f[0],my:f[1]};noClick=true}
  else if(tp.size===1){const q=[...tp.values()][0];tg={k:1,x:q.x,y:q.y,sx:q.x,sy:q.y,t0:performance.now(),moved:false}}
  else tg=null;
}
viewport.addEventListener('pointerdown',ev=>{
  if(ev.pointerType!=='touch'||!data)return;
  if(!tp.size){noClick=false;cancelAnimationFrame(flingRaf);vel=0}
  tp.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});tgStart();
  if(tp.size>1){zd.abort();if(sd){sd=null;if(splitPts.length<2)splitPts=[];draftSoon()}}
});
viewport.addEventListener('pointermove',ev=>{
  const q=tp.get(ev.pointerId);if(!q||!tg)return;
  q.x=ev.clientX;q.y=ev.clientY;
  if(tg.k===2){const m=tmid();if(m)zoomAnchor(tg.f0*m.d/tg.d,tg.mx,tg.my,m.x,m.y)}
  else{
    if(zoneMode||splitMode||hd)return;
    const dx=q.x-tg.x,dy=q.y-tg.y;
    if(!tg.moved&&Math.hypot(dx,dy)<8)return;
    tg.moved=noClick=true;pageScroll(dy,ev.timeStamp);tg.x=q.x;tg.y=q.y;
  }
});
const tpEnd=ev=>{
  if(!tp.has(ev.pointerId))return;
  const one=tp.size===1&&tg&&tg.k===1&&!tg.moved&&ev.type==='pointerup'&&performance.now()-tg.t0<350;
  const fling=tp.size===1&&tg&&tg.k===1&&tg.moved&&ev.type==='pointerup';
  tp.delete(ev.pointerId);tgStart();if(tg&&tg.k===1)tg.moved=true;
  if(!tp.size)setTimeout(()=>{noClick=false},350);
  if(fling)pageFling();
  if(one)doubleTap(ev.clientX,ev.clientY);
};
viewport.addEventListener('pointerup',tpEnd);viewport.addEventListener('pointercancel',tpEnd);
window.addEventListener('blur',()=>{tp.clear();tg=null});
viewport.addEventListener('click',ev=>{if(noClick){ev.stopPropagation();ev.preventDefault();noClick=false}},true);
let rz=0;new ResizeObserver(()=>{cancelAnimationFrame(rz);rz=requestAnimationFrame(layoutMap)}).observe(viewport);

// ---- Befehle
function stateSig(){return mapVer+'|'+roomsSig+'|'+JSON.stringify((data&&data.zones)||{})}
// Drehknoepfe sind gesperrt, solange ein Befehl laeuft oder die Karte noch auf die Antwort des Roboters wartet.
function syncRotLock(){const off=inflight||!!pending;for(const b of document.querySelectorAll('[data-rot]'))b.disabled=off}
function startPending(){pending={sig:stateSig(),until:Date.now()+25000};$('sync').hidden=false;syncRotLock();poller.now()}
function checkPending(){
  if(!pending)return;
  if(stateSig()!==pending.sig){
    pending=null;$('sync').hidden=true;holdZones=0;syncRotLock();
    if(!zonesDirty){syncZones();render()}
    toast('Karte aktualisiert.');
  }else if(Date.now()>pending.until){
    pending=null;$('sync').hidden=true;holdZones=0;syncRotLock();
    toast('Noch keine neue Karte vom Roboter.','„Karte anfordern“ fragt sie erneut ab.','warn');
  }
}
const LIVE_BLOCKED=['clean','merge','split','rename','hide_room','set_room_type','set_floor','zones','rotate_map','rename_map'];
async function post(body,label){
  if(data&&data.view==='live'&&LIVE_BLOCKED.includes(body.action)){
    toast(label+': nicht in der Live Karte.','Die Live Karte ist nur eine Ansicht. Wähle zum Bearbeiten die gespeicherte Karte.','warn');return false;
  }
  inflight=true;applySelection();applyZoneUI();syncRotLock();
  try{
    const r=await j('api/rooms/action',POST(body));
    if(!r.ok)throw new Error(r.error||'unbekannt');
    if(body.action==='merge'||body.action==='split'){selected.clear();splitMode=false;splitPts=[]}
    if(['merge','split','rename','hide_room','select_map','save_map','rename_map','rotate_map','set_floor','set_room_type','zones','request_map'].includes(body.action)){toast(label+': an den Roboter gesendet.','Die Karte aktualisiert sich, sobald er antwortet.');startPending()}
    else toast(label+': an den Roboter gesendet.');
    return true;
  }catch(e){
    pending=null;$('sync').hidden=true;
    toast(label+' fehlgeschlagen.',e.message,'err');return false;
  }finally{inflight=false;syncRotLock();render()}
}
function requestMap(){
  const frame=JSON.stringify({req_type:1,frame_type:'I',force_type:1,time:Date.now()});
  return post({action:'request_map',frame},'Karte anfordern');
}
$('clean').onclick=async()=>{
  if(selected.size===0)return;
  const ids=[...selected];
  const cc=ccOn();
  const body=[ids.map(roomName).join(', '),cc?'Es gelten die Raumwerte der Individuellen Reinigung.':'Es gelten die Reinigungsparameter der Übersicht: Saugstärke '+lbl('suction',robotState.suction)+', Wischfeuchtigkeit '+lbl('water',robotState.water)+'.'];
  const ok=await ask({title:plural(ids.length,'Raum','Räume')+' reinigen?',body,confirm:'Reinigung starten'});
  if(!ok)return;
  const times={},params={};
  if(cc)for(const id of ids){
    const r=roomEls.get(id);if(!r)continue;
    const t=csVal(r.r,'times');if(t)times[id]=t;
    params[id]={suction:csVal(r.r,'suction'),wetness:csVal(r.r,'wetness')};
  }
  post({action:'clean',ids,times,params},'Raumreinigung');
};
$('ccSw').onchange=async()=>{
  const sw=$('ccSw'),want=sw.checked;
  sw.disabled=true;
  try{const r=await j('api/command',POST({set:'CUSTOMIZED_CLEANING',value:want}));if(r.ok===false)throw new Error(r.error||'Befehl abgelehnt');robotState.customized_cleaning=want;toast('Individuelle Reinigung '+(want?'ein':'aus')+'.','An den Roboter gesendet.')}
  catch(e){sw.checked=!want;toast('Individuelle Reinigung fehlgeschlagen.',e.message,'err')}
  finally{sw.disabled=false;syncParams()}
};
// Reinigungsreihenfolge: neue Reihenfolge als {"cleanareaorder":[{"<id>":1},...]} (am HA-Trace belegt, alle Raeume der Liste).
// Raeume ohne Position in cleanareaorder lassen sich nicht ziehen.
function fullOrder(){
  return ((data&&data.rooms)||[]).filter(canOrder).sort((a,b)=>orderKey(a)-orderKey(b)||a.id-b.id).map(r=>r.id);
}
async function applyOrder(ids,label){
  const ok=await post({action:'set_order',ids},label||'Reinigungsreihenfolge');
  if(ok){ids.forEach((id,i)=>orderOv.set(id,i+1));applySort();buildRooms()}
  else applySort();
  return ok;
}
function moveRoom(id,dir){
  const ids=fullOrder(),vis=ids.filter(x=>roomEls.has(x)),i=vis.indexOf(id),j=i+dir;
  if(i<0||j<0||j>=vis.length)return;
  const rest=ids.filter(x=>x!==id),at=rest.indexOf(vis[j]);
  rest.splice(dir>0?at+1:at,0,id);
  applyOrder(rest);
}
function startOrderDrag(ev,li,id){
  if(!listEl.classList.contains('can-order')||(ev.button!=null&&ev.button>0))return;
  ev.preventDefault();
  const rect=li.getBoundingClientRect(),grab=ev.clientY-rect.top;
  const gh=li.cloneNode(true);gh.className='rghost';gh.style.cssText='left:'+rect.left+'px;top:'+rect.top+'px;width:'+rect.width+'px';
  document.body.append(gh);li.classList.add('dragging');
  const prev=document.body.style.userSelect;document.body.style.userSelect='none';
  const movable=()=>[...listEl.children].filter(o=>o!==li&&o.querySelector('.rgrip')&&!o.hidden&&o.offsetParent!==null);
  const move=e=>{
    gh.style.top=(e.clientY-grab)+'px';
    let ref=null;
    for(const o of movable()){const b=o.getBoundingClientRect();if(e.clientY<b.top+b.height/2){ref=o;break}}
    if(ref!==li.nextElementSibling&&!(ref===null&&li===listEl.lastElementChild))listEl.insertBefore(li,ref);
  };
  const end=async()=>{
    window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',end);window.removeEventListener('pointercancel',end);
    gh.remove();document.body.style.userSelect=prev;li.classList.remove('dragging');
    const dom=[...listEl.children].filter(o=>o.querySelector('.rgrip')).map(o=>Number(o.querySelector('.rbtn').dataset.id));
    const vis=dom.filter(x=>roomEls.has(x)),idx=vis.indexOf(id);
    const before=fullOrder();
    const rest=before.filter(x=>x!==id),next=vis[idx+1],prv=vis[idx-1];
    const at=next!=null?rest.indexOf(next):(prv!=null?rest.indexOf(prv)+1:rest.length);
    rest.splice(at,0,id);
    if(rest.join()===before.join()){applySort();return}
    await applyOrder(rest);
  };
  window.addEventListener('pointermove',move);window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
}
async function renameRoom(id){
  const name=await ask({title:'Raum umbenennen',input:{label:'Neuer Raumname',value:roomName(id)},confirm:'Umbenennen'});
  if(name)post({action:'rename',id,name},'Umbenennen');
}
async function hideRoom(id,hidden){
  const ok=await ask({title:'„'+roomName(id)+'“ '+(hidden?'ausblenden?':'einblenden?'),body:[hidden?'Der Raum wird in der Karte des Roboters ausgeblendet (Plugin-Befehl „delsr“). Die bisherige Liste ausgeblendeter Räume wird dabei ersetzt.':'Der Raum wird aus der Liste ausgeblendeter Räume entfernt.'],confirm:hidden?'Ausblenden':'Einblenden'});
  if(ok)post({action:'hide_room',id,hidden},hidden?'Ausblenden':'Einblenden');
}
function startSplit(id,viaKeyboard){
  if(splitMode&&splitRoom===id){setTool(null);return}
  selected.clear();selected.add(id);
  setTool('split',viaKeyboard,id);
}
$('split').onclick=ev=>{if(splitMode||selected.size===1)startSplit(splitMode?splitRoom:[...selected][0],ev.detail===0)};
$('merge').onclick=async()=>{
  if(selected.size!==2)return;
  const ids=[...selected];
  const body=['„'+roomName(ids[0])+'“ (#'+ids[0]+') und „'+roomName(ids[1])+'“ (#'+ids[1]+') werden zu einem Raum.','Die Karte wird auf dem Roboter geändert und lässt sich nicht einfach zurücknehmen.'];
  if(adjacent(ids[0],ids[1])===false)body.unshift('Warnung: Die Räume sind laut Karte nicht benachbart (nei_id). Der Roboter lehnt das vermutlich ab (Code 1). Dass Nachbarschaft nötig ist, ist eine Vermutung.');
  const ok=await ask({title:'Räume zusammenführen?',body,confirm:'Zusammenführen',danger:true});
  if(ok)post({action:'merge',ids},'Zusammenführen');
};
document.querySelectorAll('button[data-zone]').forEach(b=>b.onclick=ev=>setTool(zoneMode===b.dataset.zone?null:b.dataset.zone,ev.detail===0));
$('zoneSave').onclick=async()=>{
  finishEdit();
  const ok=await ask({title:'Zonen an den Roboter senden?',body:[[plural(zones.rect.length,'Sperrzone','Sperrzonen'),plural(zones.mop.length,'Wisch-Verbot','Wisch-Verbote'),plural(zones.line.length,'virtuelle Wand','virtuelle Wände')].join(', ')+'.','Die Zonen auf dem Roboter werden durch diese Liste ersetzt.'],confirm:'Zonen senden'});
  if(!ok)return;
  if(await post({action:'zones',walls:zones.line,zones:zones.rect,no_mops:zones.mop,extras:zoneExtra},'Zonen speichern')){zonesDirty=false;holdZones=Date.now()+25000;render()}
};
$('zoneClean').onclick=async()=>{
  if(cleanZones.length===0)return;
  const ok=await ask({title:plural(cleanZones.length,'Reinigungszone','Reinigungszonen')+' reinigen?',body:['Es gelten die Reinigungsparameter der Übersicht: Saugstärke '+lbl('suction',robotState.suction)+', Wischfeuchtigkeit '+lbl('water',robotState.water)+'.'],confirm:'Reinigung starten'});
  if(ok)post({action:'zone_clean',areas:cleanZones},'Zonenreinigung');
};
$('zoneClear').onclick=async()=>{
  finishEdit();
  const ok=await ask({title:'Alle Zonen löschen?',body:['Sperrzonen, Wisch-Verbote und virtuelle Wände werden entfernt. Dazu wird sofort eine leere Zonenliste an den Roboter gesendet.'],confirm:'Alle Zonen löschen',danger:true});
  if(!ok)return;
  if(await post({action:'zones',walls:[],zones:[],no_mops:[],extras:zoneExtra},'Zonen löschen')){
    zones={line:[],rect:[],mop:[]};cleanZones=[];zonesDirty=false;holdZones=Date.now()+25000;zkey='';setTool(null);render();renderZoneList();
  }
};
$('request').onclick=requestMap;
$('backup').onclick=()=>post({action:'backup_map'},'Karte sichern');
let mapItems=[],mapShown=null;
function markRot(){
  const it=mapItems.find(x=>x.id===selMap());
  for(const b of document.querySelectorAll('[data-rot]'))b.setAttribute('aria-pressed',it&&it.angle===Number(b.dataset.rot)?'true':'false');
}
// Kartentitel: "#<ID>: <Name> (<Breite> x <Hoehe>)"; Abmessungen nur, wo bekannt (geladene Karte).
function mapTitle(id,name,w,h){return '#'+id+': '+(name||'ohne Namen')+(w&&h?' ('+w+' x '+h+')':'')}
function fillMaps(m){
  const sel=$('mapSel'),prev=sel.value;sel.replaceChildren();
  mapItems=(m&&m.items)||[];
  for(const id of (m&&m.ids)||[]){
    const it=mapItems.find(x=>x.id===id)||{};
    const o=document.createElement('option');o.value=id;
    const cur=data&&data.map_id===id;
    o.textContent=mapTitle(id,it.name,cur?data.width:0,cur?data.height:0)+(id===m.current?' - aktiv':'');
    sel.append(o);
  }
  const lv=data&&data.live;
  if(lv&&lv.available){
    const o=document.createElement('option');o.value='live';
    o.textContent='Live Karte'+(lv.curid!=null?' (#'+lv.curid+')':'')+(lv.complete===0?' - Kartierung läuft/unvollständig':'');
    sel.append(o);
  }
  if(!sel.options.length){const o=document.createElement('option');o.value='';o.textContent='keine Kartenliste';sel.append(o)}
  else if(data&&data.view==='live')sel.value='live';
  else{const want=(!sel.disabled&&m&&m.current)||prev;if(want&&want!=='live'&&[...sel.options].some(o=>o.value==want))sel.value=want}
  mapShown=selMapNow();markRot();
}
const selMapNow=()=>Number($('mapSel').value)||null;
const selMap=()=>Number($('mapSel').value)||null;
$('mapSave').onclick=async()=>{
  if(await ask({title:'Aktuelle Karte speichern?',body:['Der Roboter legt die aktuelle Karte als gespeicherte Karte an (je nach Firmware höchstens 1 bis 4).'],confirm:'Speichern'}))post({action:'save_map'},'Karte speichern');
};
$('mapRename').onclick=async()=>{
  const id=selMap();if(!id)return;
  const name=await ask({title:'Karte '+id+' umbenennen',input:{label:'Neuer Kartenname',value:''},confirm:'Umbenennen'});
  if(name)post({action:'rename_map',map_id:id,name},'Karte umbenennen');
};
// Drehung: ein Knopf je Winkel (Gegenuhrzeigersinn). Bis zur Antwort des Roboters gesperrt.
const rotBtns=[...document.querySelectorAll('[data-rot]')];
// Auswahl einer anderen gespeicherten Karte wechselt sofort (sm); bei Fehler zurueck zur bisherigen.
$('mapSel').onchange=async()=>{
  markRot();
  const id=selMap(),sel=$('mapSel');
  if(sel.value==='live'){setViewPref('live');mapVer='';load(true);return}
  if(data&&data.view==='live'){
    // zurueck zur gespeicherten Karte: nur die Ansicht wechseln; ein Roboterbefehl ist nur noetig, wenn sie nicht aktiv ist
    setViewPref('saved');
    if(!id||id===(data.maps&&data.maps.current)){mapVer='';load(true);return}
    mapVer='';await load(true);
  }
  if(!id||id===mapShown)return;
  const before=mapShown;sel.disabled=true;
  const ok=await post({action:'select_map',map_id:id},'Karte wechseln');
  sel.disabled=false;
  if(ok)mapShown=id;else{mapShown=before;sel.value=before||'';markRot()}
};
for(const b of rotBtns){
  const angle=Number(b.dataset.rot);
  b.innerHTML=ICON('rot').replace('class="ic"','class="ic" style="transform:rotate('+(-angle)+'deg)"')+'<span>'+angle+'°</span>';
  b.title='Karte auf '+angle+'° drehen (gegen den Uhrzeigersinn)';
  b.setAttribute('aria-label',b.title);
  b.onclick=async()=>{
    const id=selMap();if(!id)return;
    if(!await ask({title:'Karte '+id+' auf '+angle+'° drehen?',body:['Dreht die Karte auf '+angle+'° (gegen den Uhrzeigersinn).'],confirm:'Drehen'}))return;
    await post({action:'rotate_map',map_id:id,angle},'Karte drehen');
  };
}
$('fastmap').onclick=async()=>{
  const ok=await ask({title:'Schnellkartierung starten?',body:['Der Roboter startet eine Schnellkartierung und fährt dafür los.'],confirm:'Schnellkartierung starten'});
  if(ok)post({action:'fast_map'},'Schnellkartierung');
};
$('reload').onclick=async()=>{
  if(zonesDirty){
    const ok=await ask({title:'Ungesendete Zonen verwerfen?',body:['Beim Aktualisieren werden die Zonen vom Roboter neu geladen. Deine Änderungen gehen verloren.'],confirm:'Verwerfen und aktualisieren',danger:true});
    if(!ok)return;
  }
  setTool(null);load(true);
};

// ---- Tabs (Pfeiltasten, Pos1/Ende)
initTabs();

// ---- Start
applySelection();applyZoneUI();
load(true);
const poller=poll(()=>load(false),()=>pending?2000:5000,true);
poll(async()=>{
  try{const s=await j('api/state?t='+Date.now());robotState=s;syncParams();setText($('ver'),s.version?'v'+s.version:'');put($('offlineAlert'),'hidden',!!s.online)}
  catch(e){}
},5000);
