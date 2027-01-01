/** Antworten und Anfragen der Python-Schnittstelle (`web.py`, `mapmodel.py`, `robot_actions.py`). */
export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }
export type JsonObject = Record<string, JsonValue>

export interface MqttClient {
  client_id: string
  peer?: string
  topics?: string[]
}

export interface RobotSummary {
  did: string
  name: string
  model: string
  online: boolean
}

export interface ErrorText {
  title: string
  desc: string | null
}

export type SuctionLevel = 'quiet' | 'standard' | 'strong' | 'turbo'
export type WaterLevel = 'low' | 'medium' | 'high'
export type Activity = 'cleaning' | 'docked' | 'returning' | 'paused' | 'idle' | 'error'

export interface RobotState {
  did: string
  online: boolean
  version?: string
  ver?: string | null
  state: string
  ha_state: Activity
  error_code: number | null
  error: string | null
  error_texts: Record<string, ErrorText>
  error_image: string | null
  battery: number | null
  cleaned_area: number | null
  cleaning_time: number | null
  suction: SuctionLevel | null
  water: WaterLevel | null
  wetness: number | null
  customized_cleaning: boolean | null
  mode: string | null
  mode_options: string[]
  cleangenius: string | null
  cleangenius_available: boolean
  cleangenius_mode: string | null
  /** Alle Werte des Roboters; nur auf Anfrage */
  props?: JsonObject
  clients?: MqttClient[]
  robots?: RobotSummary[]
}

export type Command =
  | { action: string }
  | { method: string; params: JsonObject }
  | { set: string; value: string | number | boolean }

// ---- Karte
/** [x1, y1, x2, y2] in Kartenkoordinaten (mm) */
export type Line = [number, number, number, number]
export type Point = [number, number]
export type MapView = 'live' | 'saved'

export interface RoomSetting {
  key: string
  value: string | number
}

export interface RoomAttributes {
  type?: number | null
  floor_code?: number | null
  direction_code?: number | null
  order_map?: number
  cleanset?: number[]
  wetness?: number
  route?: number
  settings?: RoomSetting[]
}

export interface RoomName {
  id: number
  name: string
  /** false: der Server hat nur eine Ersatzbezeichnung */
  named: boolean
  color: string
  hidden: boolean
}

export interface Room extends RoomName {
  attrs: RoomAttributes
  nei: number[] | null
  /** [links, oben, rechts, unten] in Bildpixeln */
  bbox: Line
}

export interface MapItem {
  id: number
  name: string
  angle: number | null
}

export interface SavedMaps {
  ids: number[]
  /** Karte des Roboters; steht nicht in `ids`, solange sie ungespeichert ist */
  current: number | null
  items: MapItem[]
}

export interface RobotMarker {
  px: number
  py: number
  a: number
}

export interface Obstacle {
  px: number
  py: number
  type: string
  code: number | string
  possibility?: number | null
}

export interface Furniture {
  px: number
  py: number
  w: number
  h: number
  rw: number
  rh: number
  a: number
  type: number | string
}

export interface MapMarkers {
  charger?: { px: number; py: number } | null
  carpets?: { pts: Point[] }[]
  furniture?: Furniture[]
  points?: { px: number; py: number }[]
  obstacles?: Obstacle[]
}

export interface RawZones {
  line?: number[][]
  rect?: number[][]
  mop?: number[][]
  nocpt?: JsonValue[]
  addcpt?: JsonValue[]
}

export interface MapGeometry {
  width: number
  height: number
  origin: Point
  grid: number
}

/** Strich der Fahrspur: Saugen, Wischen, beides oder Fahrt ohne Reinigung */
export interface PathStroke {
  kind: 'sweep' | 'mop' | 'both' | 'move'
  points: Point[]
}

export interface MapData extends MapGeometry {
  ok: true
  map_id: number
  map_name: string
  map_angle: number | null
  view: MapView
  /** Der Roboter arbeitet auf dieser Karte; nur dann gibt es Position, Spur und Raumwerte. */
  active: boolean
  mtime: number
  live: { available: boolean; curid?: number | null; complete?: number | null }
  rooms: Room[]
  room_types: Record<string, string>
  maps: SavedMaps
  zones: RawZones
  robot: RobotMarker | null
  markers: MapMarkers | null
  path: PathStroke[]
}

export interface MissingMap extends ServerProblem {
  ok: false
}

export type RobotPosition = { ok: true; map_id: number; robot: RobotMarker | null; path: PathStroke[] } | MissingMap

export type RoomValueKey = 'suction' | 'wetness' | 'times' | 'mode' | 'route'

/** `map_id`: Karte, auf die sich die Raum-IDs beziehen; ohne Angabe die Karte des Roboters */
export type RoomAction = { map_id?: number } & (
  | {
      action: 'clean'
      ids: number[]
      times: Record<number, number>
      params: Record<number, { suction: number | null; wetness: number | null }>
    }
  | { action: 'zone_clean'; areas: Line[] }
  | { action: 'merge'; ids: number[] }
  | { action: 'split'; id: number; line: Line }
  | { action: 'rename'; id: number; name: string }
  | { action: 'hide_room'; id: number; hidden: boolean }
  | { action: 'set_floor'; id: number; material: number; direction: number }
  | { action: 'set_room_type'; id: number; type: number }
  | { action: 'set_order'; ids: number[] }
  | { action: 'set_cleanset'; rooms: Record<number, Partial<Record<RoomValueKey, number>>> }
  | {
      action: 'zones'
      walls: Line[]
      zones: Line[]
      no_mops: Line[]
      extras: { nocpt: JsonValue[]; addcpt: JsonValue[] }
    }
  | { action: 'request_map'; frame: string }
  | { action: 'rename_map'; map_id: number; name: string }
  | { action: 'rotate_map'; map_id: number; angle: number }
  | { action: 'select_map'; map_id: number }
  | { action: 'save_map' | 'backup_map' | 'fast_map' }
)

// ---- Raumlisten
export interface ShortcutRoom {
  id: number
  suction: SuctionLevel | null
  water: WaterLevel | null
  times: number
  mode: string | null
  extra?: number[]
}

export interface ServerProblem {
  error?: string
  code?: string
  params?: Record<string, string | number>
}

export interface Shortcut {
  id: number
  name: string
  /** Karte der Raum-IDs; fehlt oder -1: unbekannt */
  map_id?: number
  rooms: ShortcutRoom[]
  stages: number
  editable: boolean
  extra?: boolean
  detail_problem?: ServerProblem
}

export interface ShortcutOverview extends ServerProblem {
  ok: boolean
  cached?: boolean
  items: Shortcut[]
  /** Räume der aktiven Karte */
  rooms: RoomName[]
  rooms_by_map: Record<string, RoomName[]>
  maps: SavedMaps
  options: { suction: SuctionLevel[]; water: WaterLevel[]; modes: string[] }
}

export type ShortcutAction =
  | { action: 'start' | 'delete'; id: number }
  | { action: 'rename'; id: number; name: string }
  | { action: 'save'; id: number | null; name: string; rooms: ShortcutRoom[]; map_id?: number }

// ---- Sicherungen und Diagnose
export interface Backup {
  slot: string
  file: string
  time: string
  size: number
  map_ids: string[]
  images: string[]
}

export type RobotEvent = JsonObject & { ts: string; kind: string }

export interface Diagnostics {
  clients: MqttClient[]
  events: RobotEvent[]
  uploads: { name: string; size: number; mtime: number }[]
}

export type MapCheck = JsonObject & ServerProblem & { ok: boolean }
