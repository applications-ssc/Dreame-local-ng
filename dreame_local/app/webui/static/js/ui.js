// DOM-Bausteine aller Seiten: Icons, Meldungen, Dialog, Tabs, zyklisches Abfragen.
import {command} from './lib/api.js';

export const $=id=>document.getElementById(id);
export const setText=(el,t)=>{if(el.textContent!==t)el.textContent=t};
// Nur schreiben, wenn sich etwas aendert: kein DOM-Rauschen bei jedem Poll.
export const put=(el,k,v)=>{if(el[k]!==v)el[k]=v};
export const attr=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v)};
export const ICON=n=>'<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-'+n+'"/></svg>';
// Zyklisches Abfragen; pausiert im Hintergrund-Tab und holt beim Zurueckkehren sofort nach.
export function poll(fn,ms,lazy){
  let t=null,busy=false;const cur=typeof ms==='function'?ms:()=>ms;
  const run=async()=>{clearTimeout(t);if(!document.hidden&&!busy){busy=true;try{await fn()}catch(e){}busy=false}t=setTimeout(run,cur())};
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)run()});
  if(lazy)t=setTimeout(run,cur());else run();
  return {now:run};
}
// toast(titel, detail?, kind?): Titel fett, Detail darunter in eigener Zeile.
export function toast(title,detail,kind){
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
export function ask(o){return new Promise(res=>{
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
export function initTabs(){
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
export async function sendCmd(body,label,btn,then){
  if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
  try{
    await command(body);
    toast(label+': gesendet');
  }catch(e){toast(label+' fehlgeschlagen.',e.message,'err')}
  finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}if(then)setTimeout(then,500)}
}
