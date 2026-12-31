import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { getMap, getRobotPosition, mapImageUrl, sendRoomAction } from '@/api'
import type { MapData, Point, RobotMarker, Room, RoomAction, RoomName, RoomValueKey } from '@/api/types'
import { reasonOf } from '@/i18n/reason'
import { BLOCKED_ON_LIVE_MAP, CHANGES_MAP, mapRequestFrame, orderValue, roomValue } from '@/lib/rooms'
import { msg, type Text } from '@/lib/text'
import { useSettingsStore } from './settings'
import { useUiStore } from './ui'

/** So lange warten wir nach einer Änderung auf die neue Karte des Roboters. */
const MAP_TIMEOUT_MS = 25_000

export const roomLabel = (room: Pick<RoomName, 'id' | 'name' | 'named'>): Text =>
  room.named ? room.name : msg('room.unnamed', { id: room.id })

/** Karte, Räume und Aktionen daran. Große Kartendaten liegen in `shallowRef`. */
export const useMapStore = defineStore('map', () => {
  const settings = useSettingsStore()
  const ui = useUiStore()

  // ---- Daten
  const data = shallowRef<MapData | null>(null)
  const status = ref<'loading' | 'ready' | 'missing' | 'error'>('loading')
  const loadError = shallowRef<Text | null>(null)
  const position = shallowRef<{ robot: RobotMarker | null; path: Point[] }>({ robot: null, path: [] })
  let requests = 0
  let applied = 0

  async function load() {
    const turn = ++requests
    try {
      const answer = await getMap(settings.mapView)
      if (turn < applied) return
      applied = turn
      loadError.value = null
      if (!answer.ok) {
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
      const answer = await getRobotPosition(map.view)
      if (answer.ok && data.value === map && answer.map_id === map.map_id) {
        position.value = { robot: answer.robot, path: answer.path }
      }
    } catch {
      // Den Ausfall meldet schon `load`; die nächste Abfrage holt die Position nach.
    }
  }

  const isLive = computed(() => data.value?.view === 'live')
  /** Gewählte gespeicherte Karte; in der Live-Ansicht keine */
  const savedMapId = computed(() => (isLive.value ? null : (data.value?.maps.current ?? data.value?.map_id ?? null)))
  const rotation = computed(() => data.value?.map_angle ?? 0)

  // ---- Kartenbild: neue Adresse nur, wenn sich das Bild ändert
  const imageAttempt = ref(0)
  const failedImage = ref('')
  const imageUrl = computed(() => {
    const map = data.value
    if (!map) return ''
    const hidden = map.rooms.filter((room) => room.hidden).map((room) => room.id)
    const parts = [map.view, map.map_id, map.mtime, `${map.width}x${map.height}`, `h${hidden.join('.')}`, imageAttempt.value]
    return mapImageUrl(parts.join('-'), map.view, settings.showHiddenRooms)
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
    const seen = signature()
    busy.value = true
    try {
      await sendRoomAction(action)
      const changesMap = CHANGES_MAP.has(action.action)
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
    sentOrder.value = { seen, ids }
    if (!(await run({ action: 'set_order', ids }, msg('job.order')))) sentOrder.value = before
  }
  async function setValue(room: Room, key: RoomValueKey, value: number, label: Text) {
    const seen = valueSignature(room)
    if (!(await run({ action: 'set_cleanset', rooms: { [room.id]: { [key]: value } } }, label))) return
    const previous = sentValues.value[room.id]
    const values = previous && previous.seen === seen ? previous.values : {}
    sentValues.value = { ...sentValues.value, [room.id]: { seen, values: { ...values, [key]: value } } }
  }

  return {
    data, status, loadError, position, load, trackRobot, isLive, savedMapId, rotation,
    imageAttempt, failedImage, imageUrl, imageFailed, markImageFailed, retry,
    rooms, hiddenCount, visibleRooms, nameOf,
    sentOrder, orderOf, sentValues, valueOf,
    busy, pending, run, requestMap, setOrder, setValue,
  }
})
