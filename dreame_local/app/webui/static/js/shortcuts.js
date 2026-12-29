(function(){
  let data=null,editing=null,rows=[];
  const SUCTION=LBL.suction,WATER=LBL.water,MODE=LBL.mode;
  const roomName=id=>{const r=(data.rooms||[]).find(x=>x.id===id);return r?r.name:'Raum '+id};
  const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
  function sel(opts,labels,val){const s=document.createElement('select');for(const o of opts){const op=document.createElement('option');op.value=o;op.textContent=labels[o]||o;s.append(op)}if(val&&opts.includes(val))s.value=val;return s}
  async function load(){
    $('scStatus').textContent='Lade vom Roboter …';
    try{data=await j('api/shortcuts')}catch(e){$('scStatus').textContent='Nicht erreichbar: '+e.message;return}
    $('scStatus').textContent=data.ok?'':('Roboter nicht erreichbar: '+(data.error||'')+(data.cached?' (letzter gespeicherter Stand wird gezeigt)':''));
    render();
  }
  function render(){
    const list=$('scList');list.replaceChildren();
    const items=(data&&data.items)||[];
    if(!items.length)list.append(el('p','sc-note',data&&data.ok?'Noch keine Raumliste auf dem Roboter.':'Keine Raumlisten bekannt.'));
    for(const it of items){
      const box=el('section','box sc');
      const head=el('div','sc-head');head.append(el('b',null,it.name||'(ohne Namen)'),el('span','id','#'+it.id));box.append(head);
      let txt;
      if(it.detail_error)txt='Details nicht lesbar: '+it.detail_error;
      else txt=it.rooms.map(r=>roomName(r.id)).join(' → ')||'keine Räume (andere Art von Kurzbefehl)';
      box.append(el('div','sc-rooms',txt+(it.stages>1?' · '+it.stages+' Durchgänge':'')));
      const act=el('div','sc-actions');
      const go=el('button','btn','Starten');go.type='button';go.onclick=()=>run(it);
      const ed=el('button','btn','Bearbeiten');ed.type='button';ed.disabled=!it.editable;ed.title=it.editable?'':'Dieser Kurzbefehl enthält Zonen, ganze Wohnung oder mehrere Durchgänge und wird hier nicht überschrieben.';ed.onclick=()=>edit(it);
      const dup=el('button','btn','Duplizieren');dup.type='button';dup.disabled=!it.editable||!it.rooms.length;dup.title=it.editable?'':'Dieser Kurzbefehl enthält Zonen oder mehrere Durchgänge und kann hier nicht kopiert werden.';dup.onclick=()=>duplicate(it);
      const rn=el('button','btn','Umbenennen');rn.type='button';rn.onclick=()=>rename(it);
      const del=el('button','btn danger','Löschen');del.type='button';del.onclick=()=>remove(it);
      act.append(go,ed,dup,rn,del);box.append(act);list.append(box);
    }
  }
  async function act(body,label){
    try{const r=await j('api/shortcuts/action',POST(body));if(r.ok===false)throw new Error(r.error||'abgelehnt');toast(label+': ok');return r}
    catch(e){toast(label+' fehlgeschlagen.',e.message,'err');return null}
  }
  async function run(it){
    const ok=await ask({title:'„'+it.name+'“ starten?',body:[it.rooms.map(r=>roomName(r.id)).join(', ')],confirm:'Reinigung starten'});
    if(ok)act({action:'start',id:it.id},'Start');
  }
  async function rename(it){
    const name=await ask({title:'Raumliste umbenennen',input:{label:'Neuer Name',value:it.name},confirm:'Umbenennen'});
    if(name&&await act({action:'rename',id:it.id,name},'Umbenennen'))load();
  }
  async function duplicate(it){
    const sfx=' (DUP)';
    const name=((it.name||'')+sfx).length>20?(it.name||'').slice(0,20-sfx.length)+sfx:(it.name||'')+sfx;
    const rooms=it.rooms.map(r=>({id:r.id,suction:r.suction,water:r.water,times:r.times,mode:r.mode,extra:r.extra}));
    if(await act({action:'save',id:null,name,rooms},'Duplizieren'))load();
  }
  async function remove(it){
    const ok=await ask({title:'„'+it.name+'“ löschen?',body:['Die Raumliste wird auf dem Roboter gelöscht. Automationen in HA, die sie starten, laufen dann ins Leere.'],confirm:'Löschen',danger:true});
    if(ok&&await act({action:'delete',id:it.id},'Löschen'))load();
  }
  function edit(it){
    editing=it;
    const pick=new Map((it?it.rooms:[]).map(r=>[r.id,r]));
    const order=[...pick.keys()];
    // Ausgeblendete Raeume erscheinen nur, wenn sie schon in der Liste stehen.
    for(const r of data.rooms||[])if(!pick.has(r.id)&&!r.hidden)order.push(r.id);
    rows=order.map(id=>{const r=pick.get(id);return {id,on:!!r,suction:r&&r.suction||'standard',water:r&&r.water||'medium',times:r?r.times:1,mode:r&&r.mode||data.options.modes[0]}});
    $('scName').value=it?it.name:'';
    $('scEditTitle').textContent=it?'Raumliste bearbeiten':'Neue Raumliste';
    $('scEditNote').textContent=(it&&it.extra)?'Zusatzwerte der vorhandenen Einträge bleiben erhalten.':'';
    drawRows();$('scEdit').hidden=false;$('scName').focus();
  }
  const roomColor=id=>{const r=(data.rooms||[]).find(x=>x.id===id);return r&&r.color||'#888'};
  function startDrag(ev,tr){
    if(ev.button!=null&&ev.button>0)return;
    ev.preventDefault();
    const tb=$('scRows'),rect=tr.getBoundingClientRect(),grab=ev.clientY-rect.top;
    // Halbtransparente Kopie der Zeile folgt dem Zeiger senkrecht. Die Zeile selbst
    // wandert als Platzhalter durch die Liste; Listener haengen am window, weil das
    // Umhaengen der Zeile im DOM sonst den Pointer-Capture beendet.
    const gt=document.createElement('table');gt.className='sc-table sc-ghost';
    const gb=document.createElement('tbody');gb.append(tr.cloneNode(true));gt.append(gb);
    const src=[...tr.children],dst=[...gb.firstChild.children];
    src.forEach((c,i)=>{dst[i].style.width=c.getBoundingClientRect().width+'px'});
    gt.style.cssText='position:fixed;left:'+rect.left+'px;top:'+rect.top+'px;width:'+rect.width+'px;opacity:.5;pointer-events:none;z-index:1000;margin:0;background:var(--surface-2);box-shadow:0 4px 14px rgba(0,0,0,.3)';
    document.body.append(gt);tr.classList.add('dragging');
    const prevSel=document.body.style.userSelect;document.body.style.userSelect='none';
    const move=e=>{
      gt.style.top=(e.clientY-grab)+'px';
      let ref=null;
      for(const o of tb.children){
        if(o===tr)continue;
        const b=o.getBoundingClientRect();
        if(e.clientY<b.top+b.height/2){ref=o;break}
      }
      if(ref!==tr.nextElementSibling)tb.insertBefore(tr,ref);
    };
    const end=()=>{
      window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',end);window.removeEventListener('pointercancel',end);
      gt.remove();document.body.style.userSelect=prevSel;tr.classList.remove('dragging');
      rows=[...tb.children].map(x=>x._row);drawRows();
    };
    window.addEventListener('pointermove',move);window.addEventListener('pointerup',end);window.addEventListener('pointercancel',end);
  }
  function drawRows(){
    const tb=$('scRows');tb.replaceChildren();
    rows.forEach((r,i)=>{
      const tr=document.createElement('tr');tr._row=r;tr.classList.toggle('off',!r.on);
      const c0=el('td','mv');
      const cb=document.createElement('input');cb.type='checkbox';cb.checked=r.on;cb.setAttribute('aria-label',roomName(r.id)+' aufnehmen');
      cb.onchange=()=>{r.on=cb.checked;tr.classList.toggle('off',!r.on)};
      const up=el('button','btn','↑');up.type='button';up.setAttribute('aria-label','nach oben');up.onclick=()=>{if(i>0){[rows[i-1],rows[i]]=[rows[i],rows[i-1]];drawRows()}};
      const dn=el('button','btn','↓');dn.type='button';dn.setAttribute('aria-label','nach unten');dn.onclick=()=>{if(i<rows.length-1){[rows[i+1],rows[i]]=[rows[i],rows[i+1]];drawRows()}};
      const btns=el('span','mvbtns');btns.append(up,dn);
      const grip=el('span','grip','⠿');grip.title='Ziehen, um die Reihenfolge zu ändern';grip.setAttribute('role','img');grip.setAttribute('aria-label','Zum Umreihen ziehen');
      grip.onpointerdown=e=>startDrag(e,tr);
      const col=el('span','mvcol');col.append(cb,grip);
      const mvb=el('span','mvbox');mvb.append(col,btns);c0.append(mvb);
      const chip=el('div','sc-chip');chip.title='Ziehen, um die Reihenfolge zu ändern';
      const dot=el('span','dot');dot.style.background=roomColor(r.id);
      const cnt=el('span','cnt',r.times+'×');
      chip.append(dot,el('span',null,roomName(r.id)),cnt);
      chip.onpointerdown=e=>startDrag(e,tr);
      const c1=el('td');c1.append(chip);tr.append(c0,c1);
      const s=sel(data.options.suction,SUCTION,r.suction);s.onchange=()=>{r.suction=s.value};
      const w=sel(data.options.water,WATER,r.water);w.onchange=()=>{r.water=w.value};
      const t=sel(['1','2','3'],{},String(r.times));t.onchange=()=>{r.times=Number(t.value);cnt.textContent=r.times+'×'};
      const m=sel(data.options.modes,MODE,r.mode);m.onchange=()=>{r.mode=m.value};
      for(const x of [s,w,t,m]){const td=document.createElement('td');td.append(x);tr.append(td)}
      tb.append(tr);
    });
  }
  $('scNew').onclick=()=>edit(null);
  $('scReload').onclick=load;
  $('scCancel').onclick=()=>{$('scEdit').hidden=true;editing=null};
  $('scSave').onclick=async()=>{
    const name=$('scName').value.trim();
    const chosen=rows.filter(r=>r.on).map(r=>({id:r.id,suction:r.suction,water:r.water,times:r.times,mode:r.mode,
      extra:(editing&&editing.rooms.find(x=>x.id===r.id)||{}).extra}));
    if(!name){toast('Name fehlt',null,'warn');return}
    if(!chosen.length){toast('Keine Räume ausgewählt',null,'warn');return}
    const r=await act({action:'save',id:editing?editing.id:null,name,rooms:chosen},'Speichern');
    if(r){$('scEdit').hidden=true;editing=null;load()}
  };
  load();
})();
