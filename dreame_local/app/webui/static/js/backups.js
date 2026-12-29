import {backupImageUrl,getBackups} from './lib/api.js';
import {pollState} from './shell.js';
import {$} from './ui.js';

const list=$('list');
function render(items){
  if(!items.length){list.textContent='Keine Sicherungen im Archiv gefunden.';return}
  list.textContent='';
  items.forEach(function(b){
    const box=document.createElement('section');box.className='box bk';
    const row=document.createElement('div');row.className='bk-row';
    const t=document.createElement('b');t.textContent=b.time.replace('T',' ').replace('Z',' UTC');row.appendChild(t);
    const meta=document.createElement('span');meta.textContent='Slot '+b.slot+' · Karte '+(b.map_ids.join(', ')||'?')+' · '+Math.round(b.size/1024)+' KB';row.appendChild(meta);
    const sel=document.createElement('select');sel.setAttribute('aria-label','Bild wählen');
    b.images.forEach(function(n){const o=document.createElement('option');o.value=n;o.textContent=n;sel.appendChild(o)});
    row.appendChild(sel);box.appendChild(row);
    const img=document.createElement('img');img.alt='Sicherungskarte '+b.time;img.loading='lazy';box.appendChild(img);
    function show(){if(!sel.value){img.hidden=true;return}img.hidden=false;img.src=backupImageUrl(b.slot,b.file,sel.value)}
    sel.onchange=show;show();list.appendChild(box);
  });
}
getBackups().then(render,()=>{list.textContent='Sicherungen nicht verfügbar.'});
pollState(5000);
