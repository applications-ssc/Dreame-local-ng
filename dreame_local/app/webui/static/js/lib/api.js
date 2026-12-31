// Einziger Zugang zum Server: alle Endpunkte der Web-UI. Ohne DOM; einziger Zustand ist der gewaehlte Roboter.
// URLs bleiben relativ, damit sie auch hinter HA-Ingress und Reverse-Proxys stimmen.

let robotId='';
// Alle Aufrufe der Seite gelten ab jetzt diesem Roboter; ohne Auswahl nimmt der Server den ersten.
export const useRobot=did=>{robotId=did||''};
const forRobot=url=>robotId?url+(url.includes('?')?'&':'?')+'did='+encodeURIComponent(robotId):url;

// Mit Zeitlimit, sonst bleibt das Abfragen bei einer haengenden Anfrage fuer immer stehen. Befehle warten
// serverseitig bis zu 30 s auf den Roboter, deshalb dort mehr Zeit.
async function request(url,opt){
  const c=new AbortController(),t=setTimeout(()=>c.abort(),opt&&opt.method==='POST'?60000:15000);
  let r,s;
  try{r=await fetch(forRobot(url),{...opt,signal:c.signal});s=await r.text()}
  catch(e){throw c.signal.aborted?new Error('Zeitüberschreitung, der Server antwortet nicht'):e}
  finally{clearTimeout(t)}
  let body;
  try{body=JSON.parse(s)}catch(e){throw new Error(r.ok?s.slice(0,200):'HTTP '+r.status)}
  if(body&&body.code==='unknown_robot')throw Object.assign(new Error(body.error),{code:body.code});
  return body;
}
const POST=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const fresh=(url,params)=>request(url+'?'+new URLSearchParams({t:Date.now(),...params}));
// Der Server meldet eine Ablehnung als {ok:false,error}; hier wird daraus eine Ausnahme.
async function send(url,body,fallback){
  const r=await request(url,POST(body));
  if(!r.ok)throw new Error(r.error||fallback);
  return r;
}

// props: auch alle Roboterwerte (props) liefern; nur die Diagnose braucht sie.
export async function getState(props=false){
  const s=await fresh('api/state',props?{}:{props:0});
  if(s.state===undefined)throw new Error('ungültige Antwort');
  return s;
}
// body: {action}, {method,params}, {set,value} oder {get:[...]}
export const command=body=>send('api/command',body,'Befehl abgelehnt');

// view: auto, live oder saved
export const getRooms=view=>fresh('api/rooms',{view});
export const getRobot=view=>fresh('api/robot',{view});
export const roomAction=body=>send('api/rooms/action',body,'unbekannt');
export const mapImageUrl=(version,view,showHidden)=>forRobot('api/map.png?'+new URLSearchParams({v:version,view,...(showHidden?{hidden:1}:{})}));

export const getShortcuts=()=>request('api/shortcuts');
export const shortcutAction=body=>send('api/shortcuts/action',body,'abgelehnt');

export const getBackups=()=>request('api/backups');
export const backupImageUrl=(slot,file,member)=>forRobot('api/backup_image?'+new URLSearchParams({slot,file,member}));

export const getDiagnostics=()=>request('api/diagnostics');
export const checkMap=()=>request('api/mapcheck');
