// Kartengeometrie, Zonen- und Hindernisnamen. Ohne DOM und ohne Zustand.

// Kartenkoordinaten (mm) <-> Bildpixel (y von oben); map braucht origin, grid und height
export function mapToPx(map,x,y){return [(x-map.origin[0])/map.grid,map.height-1-(y-map.origin[1])/map.grid]}
export function pxToMap(map,px,py){return [Math.round(map.origin[0]+px*map.grid),Math.round(map.origin[1]+(map.height-1-py)*map.grid)]}
export const ZONE_NAMES={nogo:'Sperrzone',nomop:'Wisch-Verbot',wall:'Virtuelle Wand',clean:'Reinigungszone'};
export const OBS_NAMES={base:'Basis',scale:'Waage',power_strip:'Steckerleiste',wire:'Kabel',toy:'Spielzeug',shoes:'Schuhe',sock:'Socke',permanent_stain:'Permanenter Fleck',trash_can:'Mülleimer',fabric:'Textilien',thread:'Kabel, Schnur, ...',stain:'Flüssige Flecken',fluid_stain:'Fleck',dried_stain:'Eingetrocknete Flecken',large_particle:'Große Partikel',pet:'Haustier',pet_supplies:'Haustierartikel',cleaning_tool:'Reinigungswerkzeuge',pen:'Stifte',obstacle:'Hindernis',fixed_furniture:'Festhaltende Möbel',unknown:'Hindernis'};
export const OBS_ICONS=new Set(Object.keys(OBS_NAMES).filter(k=>k!=='unknown'));
export const obsKind=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown+' (Typ '+o.code+')';
export const obsTitle=o=>o.type!=='unknown'&&OBS_NAMES[o.type]?OBS_NAMES[o.type]:OBS_NAMES.unknown;
export const obsName=o=>obsKind(o)+(o.possibility?' ('+o.possibility+' %)':'');
// Nahe beieinander liegende Hindernisse (Abstand < 18 Bildschirm-Pixel) zu einem Marker zusammenfassen;
// beim Hineinzoomen trennen sie sich wieder.
export function clusterObstacles(list,R){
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
