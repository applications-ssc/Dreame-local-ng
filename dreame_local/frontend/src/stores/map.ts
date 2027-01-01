import { defineStore } from 'pinia'
import { computed, ref, shallowRef, watch } from 'vue'
import { getMap, getRobotPosition, mapImageUrl, sendRoomAction } from '@/api'
import type { MapData, MapItem, PathStroke, RobotMarker, Room, RoomAction, RoomName, RoomValueKey } from '@/api/types'
import { reasonOf } from '@/i18n/reason'
import {
  BLOCKED_ON_LIVE_MAP, CHANGES_MAP, IGNORES_VIEWED_MAP, mapRequestFrame, NEEDS_ACTIVE_MAP, orderValue, roomValue,
} from '@/lib/rooms'
import { msg, type Text } from '@/lib/text'
import { useSettingsStore } from './settings'
import { useUiStore } from './ui'

/** So lange warten wir nach einer Änderung auf die neue Karte des Roboters. */
const MAP_TIMEOUT_MS = 25_000

export const roomLabel = (room: Pick<RoomName, 'id' | 'name' | 'named'>): Text =>
  room.named ? room.name : msg('room.unnamed', { id: room.id })

export const mapLabel = (items: MapItem[], id: number): Text =>
  items.find((item) => item.id === id)?.name || msg('map.number', { id })

/** Karte, Räume und Aktionen daran. Große Kartendaten liegen in `shallowRef`. */
export const useMapStore = defineStore('map', () => {
  const settings = useSettingsStore()
  const ui = useUiStore()

  // ---- Daten
  const data = shallowRef<MapData | null>(null)
  const status = ref<'loading' | 'ready' | 'missing' | 'error'>('loading')
  const loadError = shallowRef<Text | null>(null)
  const position = shallowRef<{ robot: RobotMarker | null; path: PathStroke[] }>({ robot: null, path: [] })
  let requests = 0
  let applied = 0

  async function load(): Promise<void> {
    const turn = ++requests
    const wanted = settings.mapView === 'live' ? null : settings.mapId
    try {
      const answer = await getMap(settings.mapView, wanted)
      if (turn < applied) return
      applied = turn
      loadError.value = null
      if (!answer.ok) {
        if (wanted !== null && answer.code === 'unknown_map') {
          // Die gewählte Karte gibt es nicht mehr: zurück zur Karte des Roboters.
          if (settings.mapId === wanted) settings.mapId = null
          return load()
        }
        data.value = null
        status.value = 'missing'
        return
      }
      data.value = answer
      position.value = { robot: answer.robot, path: answer.path }
      status.value = 'ready'
      checkPending()
    } catch (error) {
      if (turn < applied) return
      applied = turn
      const reason = reasonOf(error)
      if (!data.value) status.value = 'error'
      else if (!loadError.value) {
        ui.notify(msg('toast.refreshFailed'), { detail: msg('toast.refreshRetry', { reason }), kind: 'warn' })
      }
      loadError.value = reason
    }
  }

  /** Während der Fahrt nur Position und Spur nachführen. */
  async function trackRobot() {
    const map = data.value
    if (!map) return
    try {
      const answer = await getRobotPosition(map.view, listedId(map))
      if (answer.ok && data.value === map && answer.map_id === map.map_id) {
        position.value = { robot: answer.robot, path: answer.path }
      }
    } catch {
      // Den Ausfall meldet schon `load`; die nächste Abfrage holt die Position nach.
    }
  }

  const isLive = computed(() => data.value?.view === 'live')
  /** Angezeigte gespeicherte Karte, auf sie wirken alle Änderungen; in der Live-Ansicht keine */
  const mapId = computed(() => (isLive.value ? null : (data.value?.map_id ?? null)))
  const isInactive = computed(() => data.value !== null && !isLive.value && !data.value.active)
  /** Karten-ID für Anfragen; null, wenn der Server nur eine Karte ohne Liste kennt */
  const listedId = (map: MapData) => (map.view === 'saved' && map.maps.ids.includes(map.map_id) ? map.map_id : null)
  const rotation = computed(() => data.value?.map_angle ?? 0)

  // ---- Kartenbild: neue Adresse nur, wenn sich das Bild ändert
  const imageAttempt = ref(0)
  const failedImage = ref('')
  const imageUrl = computed(() => {
    const map = data.value
    if (!map) return ''
    const hidden = map.rooms.filter((room) => room.hidden).map((room) => room.id)
    const parts = [map.view, map.map_id, map.mtime, `${map.width}x${map.height}`, `h${hidden.join('.')}`, imageAttempt.value]
    return mapImageUrl(parts.join('-'), map.view, settings.showHiddenRooms, listedId(map))
  })
  const imageFailed = computed(() => imageUrl.value !== '' && failedImage.value === imageUrl.value)
  const markImageFailed = () => (failedImage.value = imageUrl.value)
  function retry() {
    imageAttempt.value++
    return load()
  }

  // ---- Räume
  const rooms = computed(() => data.value?.rooms ?? [])
  const hiddenCount = computed(() => rooms.value.filter((room) => room.hidden).length)
  const visibleRooms = computed(() => rooms.value.filter((room) => settings.showHiddenRooms || !room.hidden))
  function nameOf(id: number): Text {
    const room = rooms.value.find((entry) => entry.id === id)
    return room ? roomLabel(room) : msg('room.unnamed', { id })
  }

  // Bestätigte Änderungen gelten, bis eine neue Karte die Werte mitliefert (`seen` passt dann nicht mehr).
  const sentOrder = shallowRef<{ seen: string; ids: number[] } | null>(null)
  const orderSignature = computed(() => JSON.stringify(rooms.value.map((room) => [room.id, room.attrs.order_map])))
  function orderOf(room: Room) {
    const index = sentOrder.value?.seen === orderSignature.value ? sentOrder.value.ids.indexOf(room.id) : -1
    return index < 0 ? orderValue(room) : index + 1
  }
  const sentValues = ref<Record<number, { seen: string; values: Partial<Record<RoomValueKey, number>> }>>({})
  const valueSignature = (room: Room) => JSON.stringify(room.attrs.cleanset ?? null)
  function sentFor(room: Room) {
    const sent = sentValues.value[room.id]
    return sent && sent.seen === valueSignature(room) ? sent.values : {}
  }
  const valueOf = (room: Room, key: RoomValueKey) => sentFor(room)[key] ?? roomValue(room, key)

  // ---- Aktionen
  const busy = ref(false)
  const pending = shallowRef<{ seen: string; until: number } | null>(null)
  function signature() {
    const { view, map_id, mtime, rooms, zones } = data.value ?? {}
    return JSON.stringify([view, map_id, mtime, rooms, zones])
  }

  // ---- Kartenwechsel: Raum-IDs gelten nur innerhalb einer Karte, also nichts mitnehmen
  /** Zuletzt angezeigte Karte; bleibt stehen, während keine geladen ist */
  const shownMap = ref<number | 'live' | null>(null)
  watch(
    data,
    (map) => {
      const next = map && (map.view === 'live' ? 'live' : map.map_id)
      if (next === null || next === shownMap.value) return
      if (shownMap.value !== null) {
        sentOrder.value = null
        sentValues.value = {}
        pending.value = null
        ui.answer(null) // eine offene Rückfrage meint noch die bisherige Karte
      }
      shownMap.value = next
    },
    { flush: 'sync' },
  )

  function checkPending() {
    if (!pending.value) return
    if (signature() !== pending.value.seen) {
      pending.value = null
      ui.notify(msg('toast.mapUpdated'))
    } else if (Date.now() > pending.value.until) {
      pending.value = null
      ui.notify(msg('toast.mapTimeout'), { detail: msg('toast.mapTimeoutHint'), kind: 'warn' })
    }
  }

  /** Aktion senden und das Ergebnis melden; true, wenn der Roboter sie angenommen hat. */
  async function run(action: RoomAction, label: Text) {
    if (isLive.value && BLOCKED_ON_LIVE_MAP.has(action.action)) {
      ui.notify(msg('toast.liveBlocked', { label }), { detail: msg('toast.liveBlockedHint'), kind: 'warn' })
      return false
    }
    if (isInactive.value && NEEDS_ACTIVE_MAP.has(action.action)) {
      ui.notify(msg('toast.inactiveBlocked', { label }), { detail: msg('toast.inactiveBlockedHint'), kind: 'warn' })
      return false
    }
    const seen = signature()
    const shown = shownMap.value
    const target = data.value && !IGNORES_VIEWED_MAP.has(action.action) ? listedId(data.value) : null
    busy.value = true
    try {
      await sendRoomAction(target === null ? action : { map_id: target, ...action })
      const changesMap = CHANGES_MAP.has(action.action) && shownMap.value === shown
      if (changesMap) pending.value = { seen, until: Date.now() + MAP_TIMEOUT_MS }
      ui.notify(msg('common.sentToRobot', { label }), { detail: changesMap ? msg('toast.mapWillUpdate') : undefined })
      return true
    } catch (error) {
      pending.value = null
      ui.notify(msg('common.failed', { label }), { detail: reasonOf(error), kind: 'err' })
      return false
    } finally {
      busy.value = false
    }
  }

  const requestMap = () => run({ action: 'request_map', frame: mapRequestFrame() }, msg('job.requestMap'))

  async function setOrder(ids: number[]) {
    const seen = orderSignature.value
    const before = sentOrder.value
    const sent = { seen, ids }
    sentOrder.value = sent
    const accepted = await run({ action: 'set_order', ids }, msg('job.order'))
    if (!accepted && sentOrder.value === sent) sentOrder.value = before
  }
  async function setValue(room: Room, key: RoomValueKey, value: number, label: Text) {
    const seen = valueSignature(room)
    const shown = shownMap.value
    if (!(await run({ action: 'set_cleanset', rooms: { [room.id]: { [key]: value } } }, label))) return
    if (shownMap.value !== shown) return
    const previous = sentValues.value[room.id]
    const values = previous && previous.seen === seen ? previous.values : {}
    sentValues.value = { ...sentValues.value, [room.id]: { seen, values: { ...values, [key]: value } } }
  }

  return {
    data, status, loadError, position, load, trackRobot, isLive, mapId, isInactive, shownMap, rotation,
    imageAttempt, failedImage, imageUrl, imageFailed, markImageFailed, retry,
    rooms, hiddenCount, visibleRooms, nameOf,
    sentOrder, orderOf, sentValues, valueOf,
    busy, pending, run, requestMap, setOrder, setValue,
  }
})
