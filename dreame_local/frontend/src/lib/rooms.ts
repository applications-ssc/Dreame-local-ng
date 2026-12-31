import type { Line, MapItem, Room, RoomAction, RoomAttributes, RoomValueKey } from '@/api/types'

export type SortKey = 'order' | 'name' | 'times' | 'id'
export type SortDirection = 'asc' | 'desc'
export const SORT_KEYS: SortKey[] = ['order', 'name', 'times', 'id']
export const SORT_DEFAULTS: Record<SortKey, SortDirection> = { order: 'asc', name: 'asc', times: 'desc', id: 'asc' }

type OrderOf = (room: Room) => number | null

/** Nachbarschaft laut Karte (`seg_inf.nei_id`); null: keine Angabe. */
export function adjacent(rooms: Room[], a: number, b: number): boolean | null {
  const ofA = rooms.find((room) => room.id === a)?.nei
  const ofB = rooms.find((room) => room.id === b)?.nei
  if (!ofA && !ofB) return null
  return Boolean(ofA?.includes(b) || ofB?.includes(a))
}

/**
 * Sortierwert der Reinigungsreihenfolge (z. B. 10, 11, 12, keine Rangzahl). `cleanareaorder` der Karte
 * hat Vorrang vor dem `cleanset` des Frames.
 */
export function orderValue({ attrs }: Room): number | null {
  const value = attrs.order_map ?? attrs.settings?.find((setting) => setting.key === 'order')?.value
  return typeof value === 'number' ? value : null
}
/** Nur Räume aus `cleanareaorder` lassen sich umreihen. */
export const canOrder = (room: Room) => typeof room.attrs.order_map === 'number'

const compareNumbers = (a: number | null, b: number | null, descending = false) => {
  if (a === null || b === null) return Number(a === null) - Number(b === null)
  return descending ? b - a : a - b
}

/** Rang je Raum-ID unter allen Räumen mit Sortierwert. */
export function orderRanks(rooms: Room[], orderOf: OrderOf) {
  const ranked = rooms
    .filter((room) => orderOf(room) !== null)
    .sort((a, b) => compareNumbers(orderOf(a), orderOf(b)) || a.id - b.id)
  return new Map(ranked.map((room, index) => [room.id, index + 1]))
}

export const orderedIds = (rooms: Room[], orderOf: OrderOf) => [...orderRanks(rooms.filter(canOrder), orderOf).keys()]

/** Räume ohne Wert stehen am Ende. */
export function sortRooms(
  rooms: Room[],
  by: SortKey,
  direction: SortDirection,
  orderOf: OrderOf,
  nameOf: (room: Room) => string,
) {
  const descending = direction === 'desc'
  const sign = descending ? -1 : 1
  const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' })
  const compare: Record<SortKey, (a: Room, b: Room) => number> = {
    order: (a, b) => compareNumbers(orderOf(a), orderOf(b), descending),
    name: (a, b) => sign * collator.compare(nameOf(a), nameOf(b)),
    times: (a, b) => compareNumbers(roomValue(a, 'times'), roomValue(b, 'times'), descending),
    id: (a, b) => sign * (a.id - b.id),
  }
  return [...rooms].sort((a, b) => compare[by](a, b) || compareNumbers(orderOf(a), orderOf(b)) || a.id - b.id)
}

/**
 * Einen Raum in der vollständigen Reihenfolge verschieben. `visible` ist die neue Folge der sichtbaren
 * Räume; ausgeblendete und weggefilterte behalten ihren Platz.
 */
export function moveInOrder(full: number[], visible: number[], moved: number): number[] {
  const rest = full.filter((id) => id !== moved)
  const index = visible.indexOf(moved)
  const next = visible[index + 1]
  const previous = visible[index - 1]
  let at = rest.length
  if (next !== undefined) at = rest.indexOf(next)
  else if (previous !== undefined) at = rest.indexOf(previous) + 1
  rest.splice(at, 0, moved)
  return rest
}

// ---- Bodenart: Werte wie mapactions.build_map_payload('set_floor')
export const WOOD = 1
export const FLOORS = ['0_0', '1_0', '1_1', '2_0', '5_0', '6_0', '7_0']
/** Format nach Tasshack, am MOVA noch nicht geprüft. */
export const UNVERIFIED_FLOORS = new Set([0, 5, 6, 7])
export const parseFloor = (value: string) => {
  const [material = 0, direction = 0] = value.split('_').map(Number)
  return { material, direction }
}
export function floorValue({ floor_code: material, direction_code: direction }: RoomAttributes) {
  const value = `${material}_${material === WOOD && direction === 1 ? 1 : 0}`
  return FLOORS.includes(value) ? value : null
}

// ---- Raumwerte der Individuellen Reinigung
export const ROOM_VALUES: RoomValueKey[] = ['times', 'mode', 'suction', 'wetness', 'route']
export const MOPPING_ONLY = 1
export const WETNESS = { min: 1, max: 32 }
export const ROOM_VALUE_CHOICES = { times: [1, 2, 3], mode: [0, 1, 2], suction: [0, 1, 2, 3], route: [1, 2, 3] }
const CLEANSET_INDEX = { suction: 0, times: 2, mode: 4 }

export function roomValue({ attrs }: Room, key: RoomValueKey): number | null {
  if (key === 'wetness' || key === 'route') return attrs[key] ?? null
  const value = attrs.cleanset?.[CLEANSET_INDEX[key]]
  return typeof value === 'number' ? value : null
}

export type WetnessBand = 'low' | 'medium' | 'high'
/** Bänder der Hersteller-App */
export const wetnessBand = (value: number): WetnessBand => (value <= 5 ? 'low' : value >= 27 ? 'high' : 'medium')

// ---- Karte
export const ROTATIONS = [0, 90, 180, 270]
/** Aktionen, die nur auf der gespeicherten Karte möglich sind */
export const BLOCKED_ON_LIVE_MAP = new Set<RoomAction['action']>([
  'clean', 'merge', 'split', 'rename', 'hide_room', 'set_room_type', 'set_floor', 'zones', 'rotate_map', 'rename_map',
])
/** Der Roboter wendet sie auf seine eigene Karte an, weil der Befehl keine Karte nennt (`CURRENT_MAP_ONLY` im Server). */
export const NEEDS_ACTIVE_MAP = new Set<RoomAction['action']>([
  'clean', 'zone_clean', 'hide_room', 'zones', 'set_order', 'set_cleanset',
])
/** Betreffen die Karte, die der Roboter gerade geladen hat, nicht die angezeigte */
export const IGNORES_VIEWED_MAP = new Set<RoomAction['action']>(['request_map', 'save_map', 'fast_map'])
/** Aktionen, nach denen der Roboter eine neue Karte schickt */
export const CHANGES_MAP = new Set<RoomAction['action']>([
  'merge', 'split', 'rename', 'hide_room', 'select_map', 'save_map', 'rename_map', 'rotate_map', 'set_floor',
  'set_room_type', 'zones', 'request_map',
])
export const angleOf = (items: MapItem[], id: number | null) => items.find((item) => item.id === id)?.angle ?? null

/** Anfrage an den Roboter für ein vollständiges Kartenbild (REQUEST_MAP) */
export const mapRequestFrame = () =>
  JSON.stringify({ req_type: 1, frame_type: 'I', force_type: 1, time: Date.now() })

export const toLine = (values: number[]) => values.slice(0, 4) as Line
