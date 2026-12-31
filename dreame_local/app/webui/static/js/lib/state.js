// Gemeinsamer Roboterstatus (api/state) einer Seite: genau eine Abfrage fuer alle Teile, ohne DOM.
// Entspricht spaeter einem Pinia-Store: data und failed sind der Zustand, refresh() die Aktion.
import {getState} from './api.js';

const listeners=new Set();
let started=0,applied=0;

export const robot={
  data:null,     // letzte gueltige Antwort, bleibt bei einem Fehler stehen
  failed:false,  // letzte Abfrage gescheitert
  error:null,    // Grund dafuer
  withProps:false, // data.props mitladen (Diagnose)
  async refresh(){
    const n=++started;
    let data=null,error=null;
    try{data=await getState(robot.withProps)}catch(e){error=e}
    if(n<applied)return; // eine spaeter gestartete Abfrage war schneller
    applied=n;
    if(data)robot.data=data;
    robot.failed=!data;
    robot.error=error;
    for(const fn of listeners)fn(robot.data,robot.failed);
  },
  subscribe(fn){listeners.add(fn);return ()=>listeners.delete(fn)}
};
