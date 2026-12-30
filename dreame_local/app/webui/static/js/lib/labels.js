// Deutsche Anzeigenamen; reine Daten ohne DOM.

const CHIP_ST={CHARGING:'Aufladen',SMART_CHARGING:'Aufladen',CHARGING_COMPLETED:'Voll geladen',IDLE:'Bereit',WAITING_FOR_TASK:'Wartet',PAUSED:'Pausiert',
  SWEEPING:'Reinigen',MOPPING:'Reinigen',SWEEPING_AND_MOPPING:'Reinigen',SPOT_CLEANING:'Reinigen',SECOND_CLEANING:'Reinigen',RETURNING:'Rückfahrt',
  ERROR:'Fehler',WASHING:'Wäscht Pads',DRYING:'Trocknet',AUTO_EMPTYING:'Leert Behälter',UPGRADING:'Update',RETURNING_TO_WASH:'Rückfahrt',
  ENTERING_DOCK:'Rückfahrt',LEAVING_DOCK:'Startet',UNKNOWN:'Unbekannt'};
const LBL={
  suction:{quiet:'Leise',standard:'Standard',strong:'Max',turbo:'Turbo'},
  water:{low:'Fast trocken',medium:'Feucht',high:'Nass'},
  mode:{sweeping:'Saugen',mopping:'Wischen',sweeping_and_mopping:'Saugen und Wischen',mopping_after_sweeping:'Wischen nach dem Saugen'},
  state:{UNKNOWN:'Unbekannt',SWEEPING:'Saugt',IDLE:'Bereit',PAUSED:'Pausiert',ERROR:'Fehler',RETURNING:'Fährt zur Basis',CHARGING:'Lädt',MOPPING:'Wischt',
    DRYING:'Trocknet Wischpads',WASHING:'Wäscht Wischpads',RETURNING_TO_WASH:'Fährt zur Waschstation',BUILDING:'Erstellt Karte',SWEEPING_AND_MOPPING:'Saugt und wischt',
    CHARGING_COMPLETED:'Voll geladen',UPGRADING:'Firmware-Update',CLEAN_SUMMON:'Wird zur Reinigung gerufen',STATION_RESET:'Station wird zurückgesetzt',
    RETURNING_INSTALL_MOP:'Fährt zum Anbringen der Wischpads',RETURNING_REMOVE_MOP:'Fährt zum Abnehmen der Wischpads',WATER_CHECK:'Wasserkontrolle',
    CLEAN_ADD_WATER:'Wasser wird nachgefüllt',WASHING_PAUSED:'Wischpad-Reinigung pausiert',AUTO_EMPTYING:'Leert Staubbehälter',REMOTE_CONTROL:'Ferngesteuert',
    SMART_CHARGING:'Lädt (smart)',SECOND_CLEANING:'Zweiter Durchgang',HUMAN_FOLLOWING:'Folgt einer Person',SPOT_CLEANING:'Punktreinigung',
    RETURNING_AUTO_EMPTY:'Fährt zum Entleeren',WAITING_FOR_TASK:'Wartet auf Auftrag',STATION_CLEANING:'Station wird gereinigt',RETURNING_TO_DRAIN:'Fährt zum Abpumpen',
    DRAINING:'Wasser wird abgepumpt',AUTO_WATER_DRAINING:'Wasser wird automatisch abgepumpt',EMPTYING:'Wird entleert',DUST_BAG_DRYING:'Staubbeutel wird getrocknet',
    DUST_BAG_DRYING_PAUSED:'Staubbeutel-Trocknung pausiert',HEADING_TO_EXTRA_CLEANING:'Fährt zur Zusatzreinigung',EXTRA_CLEANING:'Zusatzreinigung',
    FINDING_PET_PAUSED:'Haustiersuche pausiert',FINDING_PET:'Sucht Haustier',SHORTCUT:'Raumliste läuft',MONITORING:'Überwachung',MONITORING_PAUSED:'Überwachung pausiert',
    INITIAL_DEEP_CLEANING:'Erste Tiefenreinigung',INITIAL_DEEP_CLEANING_PAUSED:'Erste Tiefenreinigung pausiert',SANITIZING:'Desinfiziert',
    SANITIZING_WITH_DRY:'Desinfiziert und trocknet',CHANGING_MOP:'Wechselt Wischpads',CHANGING_MOP_PAUSED:'Wischpad-Wechsel pausiert',
    FLOOR_MAINTAINING:'Bodenpflege',FLOOR_MAINTAINING_PAUSED:'Bodenpflege pausiert',REMOTE_PICKUP:'Wird abgeholt',ARRANGING_ITEMS:'Sortiert Gegenstände',
    PET_GUARDING:'Haustier-Bewachung',PET_GUARDING_PAUSED:'Haustier-Bewachung pausiert',INSTALLING_MOP:'Bringt Wischpads an',UNINSTALLING_MOP:'Nimmt Wischpads ab',
    INTELLIGENT_RECHARGING:'Lädt zwischendurch',ASSISTED_CLEANING:'Assistierte Reinigung',ENTERING_DOCK:'Fährt in die Basis',LEAVING_DOCK:'Verlässt die Basis',
    NAVIGATING_TO_CLIMBER:'Fährt zum Treppensteiger',DOCKING_TO_CLIMBER:'Dockt am Treppensteiger an',CLIMBER_DOCKED:'Am Treppensteiger',
    CLIMBER_NAVIGATING:'Fährt mit Treppensteiger',CLIMBING_STAIRS:'Steigt Treppe',CLIMBING_STAIRS_COMPLETED:'Treppe geschafft',CLIMBER_AT_DOCK:'Treppensteiger an Basis',
    CLIMBER_LEAVING_DOCK:'Treppensteiger verlässt Basis'}
};
/* Deutsche Anzeigenamen (Quelle: Tasshack-Übersetzung de.json); Rohwerte bleiben für die API unverändert. */
export const lbl=(k,v)=>v==null||v===''?'–':((LBL[k]||{})[v]||(LBL[k]||{})[String(v).toUpperCase()]||v);
// Kurzform fuer den Status-Chip im Kopf
export const chipLabel=state=>CHIP_ST[state]||LBL.state[state]||state;
export const labels=kind=>LBL[kind];
// Feuchtigkeit 1..32 in den drei Baendern der Hersteller-App
export const wetLabel=v=>v<=5?'Fast trocken':v>=27?'Nass':'Feucht';
export const plural=(n,one,many)=>n+' '+(n===1?one:many);
