const SUB_DE={cleaning:'Reinigung läuft',docked:'An der Basis',returning:'Unterwegs zur Basis',paused:'Reinigung pausiert',idle:'Bereit',error:'Eingriff nötig'};
let last={};
function fmt(v,u){return v!=null&&v!==''?v+u:'–'}
function applyState(s,failed){
  $('home').classList.toggle('stale',!!failed);
  $('lostAlert').hidden=!failed;
  if(!s)return;
  $('ver').textContent=s.version?'v'+s.version:'';
  $('offlineAlert').hidden=failed||!!s.online;
  const raw=s.state||'UNKNOWN';
  $('stateText').textContent=lbl('state',raw);
  $('stateText').title=raw;
  $('substate').textContent=SUB_DE[s.ha_state]||'';
  document.querySelector('.state-line').dataset.ha=s.ha_state||'';
  const b=s.battery;
  $('battText').textContent=b!=null?b+' %':'–';
  const bar=$('battBar');bar.firstElementChild.style.width=(b!=null?Math.max(0,Math.min(100,b)):0)+'%';
  bar.dataset.low=b!=null&&b<20;
  if(b!=null)bar.setAttribute('aria-valuenow',b);else bar.removeAttribute('aria-valuenow');
  const err=s.error_title||s.error;
  $('errAlert').hidden=!err;
  if(err){const t=$('errText');t.replaceChildren();const st=document.createElement('strong');st.textContent='Fehler: ';t.append(st,err+(s.error_code!=null?' (Code '+s.error_code+')':''));if(s.error_desc){t.append(document.createElement('br'),s.error_desc)}const im=$('errImg');if(s.error_image){if(im.getAttribute('src')!==s.error_image)im.src=s.error_image;im.hidden=false}else{im.hidden=true;im.removeAttribute('src')}}
  $('area').textContent=fmt(s.cleaned_area,' m²');
  $('time').textContent=s.cleaning_time!=null ? s.cleaning_time+' min' : '–';
  $('fw').textContent=s.ver||'–';
  $('clients').textContent=(s.clients||[]).map(c=>c.client_id).join(', ')||'keine';
  for(const [id,key] of [['suction','suction'],['water','water']]){
    const el=$(id);if(s[key]&&document.activeElement!==el)el.value=s[key];
  }
  const modeSel=$('mode');
  if(Array.isArray(s.mode_options)){
    const want=s.mode_options.join('|');
    if(modeSel.dataset.opts!==want){
      modeSel.dataset.opts=want;
      modeSel.replaceChildren(Object.assign(new Option('–',''),{disabled:true,hidden:true}),...s.mode_options.map(o=>new Option(lbl('mode',o),o)));
    }
  }
  if(s.mode&&document.activeElement!==modeSel)modeSel.value=s.mode;
  // CleanGenius: bei "An" ersetzt die Modusauswahl Saugstärke, Wischfeuchtigkeit und Modus.
  // Individuelle Reinigung: die Raumwerte ersetzen die globalen Parameter, diese sind dann ausgegraut.
  const ccKnown=s.customized_cleaning!=null,cc=s.customized_cleaning===true&&s.customized_cleaning_available!==false;
  $('f-cc').hidden=!ccKnown;
  if(ccKnown&&document.activeElement!==$('cc'))$('cc').checked=cc;
  const cgBlock=!!s.cleangenius&&s.cleangenius!=='off';
  $('cc').disabled=cgBlock;
  $('ccText').textContent=cgBlock?'Nicht verfügbar (CleanGenius ist an)':cc?'Ein (Werte je Raum unter „Karte & Räume“)':'Aus';
  $('params').classList.toggle('cc-on',cc);
  for(const id of ['suction','water','mode','wet'])$(id).disabled=cc;
  for(const id of ['f-suction','f-water','f-wet','f-mode'])$(id).classList.add('perglobal');
  // Feuchtigkeit als Schieber 1..32, wo der Roboter einen Feuchtigkeitswert hat; sonst die Auswahl.
  const wetOn=s.wetness!=null;
  $('f-wet').hidden=!wetOn;
  if(wetOn){
    if(document.activeElement!==$('wet'))$('wet').value=s.wetness;
    showWet();
  }
  const cgOn=!!s.cleangenius&&s.cleangenius!=='off';
  $('f-cg').hidden=!s.cleangenius_available;
  $('f-cgmode').hidden=!(s.cleangenius_available&&cgOn);
  for(const id of ['f-suction','f-mode'])$(id).hidden=cgOn;
  $('f-water').hidden=cgOn||wetOn;
  if(wetOn)$('f-wet').hidden=cgOn;
  if(s.cleangenius&&document.activeElement!==$('cg'))$('cg').value=s.cleangenius;
  if(s.cleangenius_mode&&document.activeElement!==$('cgmode'))$('cgmode').value=s.cleangenius_mode;
}
const wetLabel=v=>v<=5?'Fast trocken':v>=27?'Nass':'Feucht';
function showWet(){const v=Number($('wet').value);$('wetOut').textContent=v+' · '+wetLabel(v);$('wet').title=wetLabel(v)+' ('+v+')'}
async function tick(){
  try{const s=await j('api/state?t='+Date.now());if(s.state===undefined)throw new Error('ungültige Antwort');last=s;applyState(s,false)}
  catch(e){applyState(last.state!==undefined?last:null,true)}
}
const send=(body,label,btn)=>sendCmd(body,label,btn,tick);
document.querySelectorAll('button[data-cmd]').forEach(b=>b.onclick=()=>send({action:b.dataset.cmd},b.textContent.trim(),b));
for(const [id,prop,label] of [['suction','SUCTION_LEVEL','Saugstärke'],['water','WATER_VOLUME','Wischfeuchtigkeit'],['mode','CLEANING_MODE','Modus'],['cg','CLEANGENIUS','CleanGenius'],['cgmode','CLEANGENIUS_MODE','CleanGenius-Modus']]){
  const el=$(id);
  el.onchange=async()=>{
    if(!el.value)return;
    el.disabled=true;
    await send({set:prop,value:el.value},label+' '+(lbl(id,el.value)));
    el.disabled=false;
  };
}
$('wet').oninput=showWet;
$('wet').onchange=async()=>{const v=Number($('wet').value);$('wet').disabled=true;await send({set:'WETNESS_LEVEL',value:v},'Wischfeuchtigkeit '+v+' ('+wetLabel(v)+')');$('wet').disabled=false};
$('cc').onchange=async()=>{const el=$('cc'),want=el.checked;el.disabled=true;await send({set:'CUSTOMIZED_CLEANING',value:want},'Individuelle Reinigung '+(want?'ein':'aus'));el.disabled=false};
poll(tick,3000);
