// Ereignisse der Diagnose fuer die Anzeige aufbereiten; ohne DOM.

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
export function evBody(rest){return JSON.stringify(deepParse(rest))}
function evLine(e){const {ts,kind,...rest}=e;return ts+' '+kind+' '+evBody(rest)}
// command_result unter das zugehoerige command (gleicher Roboter, gleiche id) gruppieren; ohne passendes command in der Anzeige bleibt es eigenstaendig.
export function groupEvents(ev){
  const cmds=new Map(),key=e=>(e.did||'')+'/'+e.id;
  for(const e of ev)if(e.kind==='command'&&e.id!=null&&!cmds.has(key(e)))cmds.set(key(e),{e,res:[]});
  const out=[];
  for(const e of ev){
    if(e.kind==='command_result'&&cmds.has(key(e))){cmds.get(key(e)).res.push(e);continue}
    out.push(e.kind==='command'&&cmds.has(key(e))&&cmds.get(key(e)).e===e?cmds.get(key(e)):{e,res:[]});
  }
  for(const g of out)g.res.reverse();
  return out;
}
export const groupLines=g=>[evLine(g.e),...g.res.map(r=>'  └> '+evLine(r))].join('\n');
