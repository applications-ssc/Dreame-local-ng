// Regeln rund um Raeume: Reihenfolge, Sortierung, Bodenart und Raumwerte. Ohne DOM und ohne Zustand.

// Nachbarschaft laut seg_inf.nei_id: true/false, null = keine Daten (dann keine Warnung)
export function adjacent(rooms,a,b){
  const ra=(rooms||[]).find(r=>r.id===a),rb=(rooms||[]).find(r=>r.id===b);
  const na=ra&&ra.nei,nb=rb&&rb.nei;
  if(!na&&!nb)return null;
  return (na||[]).includes(b)||(nb||[]).includes(a);
}
// Auswahl auf existierende Raeume beschraenken (z. B. nach Zusammenfuehren/Teilen).
export function pruneSelection(sel,rooms){const ids=new Set((rooms||[]).map(r=>r.id));for(const id of [...sel]) if(!ids.has(id)) sel.delete(id)}

// Sortierwert der Reinigungsreihenfolge laut Karte; null = keiner
export function orderValue(r){
  const a=r.attrs||{},o=(a.settings||[]).find(x=>x.key==='order');
  const v=typeof a.order_map==='number'?a.order_map:(o&&o.value!=null?o.value:null);
  return typeof v==='number'?v:null;
}
export const canOrder=r=>typeof (r.attrs||{}).order_map==='number';
export function timesOf(r){const t=((r.attrs||{}).settings||[]).find(x=>x.key==='times');return t&&typeof t.value==='number'?t.value:null}
// Rang je Raum-ID; key(r) liefert den Sortierwert
export function orderRanks(rooms,key){
  const k=rooms.map(r=>[key(r),r.id]).filter(x=>x[0]!=null).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  return new Map(k.map((x,i)=>[x[1],i+1]));
}
export function orderedIds(rooms,key){
  return rooms.filter(canOrder).sort((a,b)=>key(a)-key(b)||a.id-b.id).map(r=>r.id);
}
export const SORT_DEF={order:'asc',name:'asc',times:'desc',id:'asc'};
const cmpNum=(a,b,desc)=>a==null?(b==null?0:1):b==null?-1:(desc?b-a:a-b);
// by: order, name, times oder id; Raeume ohne Wert stehen am Ende
export function sortRooms(rooms,by,desc,key){
  const nm=r=>(r.name||'Raum '+r.id),sg=desc?-1:1;
  const cmp={
    order:(a,b)=>cmpNum(key(a),key(b),desc),
    name:(a,b)=>sg*nm(a).localeCompare(nm(b),'de',{numeric:true,sensitivity:'base'}),
    times:(a,b)=>cmpNum(timesOf(a),timesOf(b),desc),
    id:(a,b)=>sg*(a.id-b.id),
  }[by]||(()=>0);
  return [...rooms].sort((a,b)=>cmp(a,b)||cmpNum(key(a),key(b))||a.id-b.id);
}

// Werte (material,direction) wie mapactions.build_map_payload('set_floor'): Holz horizontal/vertikal, Fliese.
export const FLOORS=[['0,0','Kein Material'],['1,0','Holz · horizontal'],['1,1','Holz · vertikal'],['2,0','Fliese'],['5,0','Mittel- bis Hochflorteppich'],['6,0','Kurzflorteppich'],['7,0','Teppich']];
export const FLOOR_UNVERIFIED=new Set([0,5,6,7]); // Nutzlast nach Tasshack, am MOVA noch nicht geprüft
export function floorValue(a){
  if(a.floor_code===2)return '2,0';
  if([0,5,6,7].includes(a.floor_code))return a.floor_code+',0';
  if(a.floor_code===1)return /^vert/.test(a.direction||'')?'1,1':'1,0';
  return '';
}

// Raumwerte der Individuellen Reinigung
export const CS_MODES={0:'Saugen',1:'Wischen',2:'Wischen und Saugen'};
export const CS_ROUTES={1:'Standard',2:'Intensiv',3:'Tief'};
export const CS_META={
  times:['Wiederholungen','Wiederholungen der Reinigung'],
  mode:['Modus','Modus (Saugen, Wischen oder beides)'],
  suction:['Saugkraft','Saugkraft 0 bis 3 (0 Leise, 1 Standard, 2 Max, 3 Turbo)'],
  wetness:['Feuchtigkeit','Feuchtigkeit 1 bis 32 (1–5 fast trocken, 6–26 feucht, 27–32 nass)'],
  route:['Route','Route (Standard, Intensiv, Tief); nur im Modus Wischen']
};
// Wert eines Feldes; picked enthaelt eben gesendete Werte, die der Frame noch nicht zeigt
export function roomValue(r,k,picked){
  if(picked&&picked[k]!=null)return picked[k];
  const a=r.attrs||{},c=a.cleanset;
  if(k==='wetness')return a.wetness!=null?a.wetness:null;
  if(k==='route')return a.route!=null?a.route:null;
  if(!Array.isArray(c))return null;
  const i={suction:0,times:2,mode:4}[k];
  return typeof c[i]==='number'?c[i]:null;
}

// Kartentitel: "#<ID>: <Name> (<Breite> x <Hoehe>)"; Abmessungen nur, wo bekannt (geladene Karte).
export function mapTitle(id,name,w,h){return '#'+id+': '+(name||'ohne Namen')+(w&&h?' ('+w+' x '+h+')':'')}
// Aktionen, die nur auf der gespeicherten Karte moeglich sind
export const LIVE_BLOCKED=['clean','merge','split','rename','hide_room','set_room_type','set_floor','zones','rotate_map','rename_map'];
