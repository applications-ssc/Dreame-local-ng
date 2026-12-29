// Zeichen-Steuerung fuer Zonen und Waende (reine Logik, ohne DOM). Koordinaten in SVG-Pixeln (px),
// Bildschirmpunkte (scr) nur fuer Schwellen und Doppelklick. env liefert die Anbindung an die Listen.
const ZD_DRAG_PX=6,ZD_DBL_MS=400,ZD_DBL_PX=14;
export function zdCreate(env){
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
export function zdHandles(arr,isRect){
  const h=[{id:'p1',x:arr[0],y:arr[1]},{id:'p2',x:arr[2],y:arr[3]}];
  if(isRect)h.push({id:'c3',x:arr[0],y:arr[3]},{id:'c4',x:arr[2],y:arr[1]});
  return h;
}
export function zdMoveHandle(arr,id,x,y){
  const r=arr.slice(0,4);
  if(id==='p1'){r[0]=x;r[1]=y}else if(id==='p2'){r[2]=x;r[3]=y}
  else if(id==='c3'){r[0]=x;r[3]=y}else if(id==='c4'){r[2]=x;r[1]=y}
  return r;
}
// Standardende bei einfachem Klick: size Pixel nach rechts (Wand) bzw. rechts unten (Flaeche), am Rand gespiegelt
export function zdDefaultEnd(kind,a,size,w,h){
  const dx=a[0]+size<=w?size:-size;
  if(kind==='wall')return [a[0]+dx,a[1]];
  const dy=a[1]+size<=h?size:-size;
  return [a[0]+dx,a[1]+dy];
}
