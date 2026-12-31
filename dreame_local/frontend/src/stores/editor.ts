import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import type { JsonValue, Line, Point } from '@/api/types'
import { distance, lineToMap, pixelToMap } from '@/lib/geometry'
import { toLine } from '@/lib/rooms'
import { msg } from '@/lib/text'
import {
  createZoneDrawing, defaultEnd, moveHandle,
  type DrawPhase, type HandleId, type ZoneKind, type ZoneRef,
} from '@/lib/zonedraw'
import { useMapStore } from './map'
import { useUiStore } from './ui'

export type Tool = 'split' | ZoneKind
type Zones = Record<ZoneKind, Line[]>
/** Kantenlänge einer Zone nach einem einfachen Klick */
const DEFAULT_ZONE_MM = 1000

/** Auswahl, Zeichenwerkzeug und Zonen des Karteneditors. */
export const useEditorStore = defineStore('editor', () => {
  const map = useMapStore()
  const ui = useUiStore()

  // ---- Auswahl: in der Reihenfolge des Antippens, so wird auch gereinigt
  const selected = ref<number[]>([])
  watch(
    () => map.visibleRooms,
    (rooms) => {
      // Zusammengeführte, geteilte oder ausgeblendete Räume fallen aus der Auswahl.
      const ids = new Set(rooms.map((room) => room.id))
      if (selected.value.some((id) => !ids.has(id))) selected.value = selected.value.filter((id) => ids.has(id))
    },
  )
  function toggle(id: number) {
    if (tool.value === 'split') setTool(null)
    selected.value = selected.value.includes(id)
      ? selected.value.filter((entry) => entry !== id)
      : [...selected.value, id]
  }
  function select(ids: number[]) {
    if (tool.value === 'split') setTool(null)
    selected.value = ids
  }

  // ---- Werkzeug
  const tool = ref<Tool | null>(null)
  const zoneTool = computed(() => (tool.value === 'split' ? null : tool.value))
  /** Mit der Tastatur gewählt: Die Karte übernimmt den Fokus und zeigt ein Fadenkreuz. */
  const byKeyboard = ref(false)
  function setTool(next: Tool | null, viaKeyboard = false) {
    splitPoints.value = []
    byKeyboard.value = viaKeyboard
    tool.value = next
    drawing.setTool(zoneTool.value)
  }
  watch(
    () => map.data === null,
    (missing) => {
      if (missing) setTool(null)
    },
  )

  // ---- Raum teilen
  const splitPoints = ref<Point[]>([])
  const splitRoom = computed(() => (tool.value === 'split' ? (selected.value[0] ?? null) : null))
  /** Setzt einen Punkt der Teilungslinie; der zweite fragt nach und sendet. */
  async function addSplitPoint(point: Point) {
    const id = splitRoom.value
    if (id === null || !map.data || splitPoints.value.length > 1) return
    splitPoints.value = [...splitPoints.value, point]
    const [a, b] = splitPoints.value
    if (!a || !b) return
    if (distance(a, b) < 2) {
      splitPoints.value = []
      ui.notify(msg('toast.pointsTooClose'), { detail: msg('toast.pointsTooCloseHint'), kind: 'warn' })
      return
    }
    const line = lineToMap(map.data, a, b)
    const confirmed = await ui.confirm({
      title: msg('dialog.splitTitle'),
      body: [msg('dialog.splitBody', { name: map.nameOf(id), id }), msg('dialog.irreversible')],
      confirm: msg('dialog.splitConfirm'),
      danger: true,
    })
    splitPoints.value = []
    if (!confirmed) {
      ui.notify(msg('toast.splitCancelled'), { detail: msg('toast.splitCancelledHint'), kind: 'info' })
      return
    }
    setTool(null)
    if (await map.run({ action: 'split', id, line }, msg('job.split'))) selected.value = []
  }

  // ---- Zonen
  const noZones = (): Zones => ({ nogo: [], nomop: [], wall: [], clean: [] })
  const zones = ref<Zones>(noZones())
  let extras: { nocpt: JsonValue[]; addcpt: JsonValue[] } = { nocpt: [], addcpt: [] }
  /** Lokale Änderungen, die der Roboter noch nicht kennt */
  const dirty = ref(false)
  const editing = ref<ZoneRef | null>(null)
  const phase = ref<DrawPhase>('idle')
  let known = ''

  const zoneCount = computed(() => Object.values(zones.value).reduce((sum, list) => sum + list.length, 0))
  const isEditing = (kind: ZoneKind, index: number) => editing.value?.kind === kind && editing.value.index === index

  function syncZones() {
    const raw = map.data?.zones
    // Solange der Roboter eine Änderung noch nicht bestätigt hat, wäre seine Liste veraltet.
    if (!raw || dirty.value || map.pending) return
    const signature = JSON.stringify(raw)
    if (signature === known) return
    known = signature
    drawing.cancel()
    if (editing.value?.kind !== 'clean') editing.value = null
    const lines = (list: number[][] | undefined) => (list ?? []).map(toLine)
    zones.value = { nogo: lines(raw.rect), nomop: lines(raw.mop), wall: lines(raw.line), clean: zones.value.clean }
    extras = { nocpt: raw.nocpt ?? [], addcpt: raw.addcpt ?? [] }
  }

  function touched(kind: ZoneKind) {
    // Reinigungszonen gelten nur für die nächste Fahrt und werden nicht gespeichert.
    if (kind !== 'clean') dirty.value = true
  }
  function setLine({ kind, index }: ZoneRef, line: Line) {
    zones.value[kind][index] = line
    touched(kind)
  }
  function removeZone({ kind, index }: ZoneRef) {
    zones.value[kind].splice(index, 1)
    touched(kind)
    const current = editing.value
    if (current?.kind !== kind) return
    if (current.index === index) editing.value = null
    else if (current.index > index) editing.value = { kind, index: current.index - 1 }
  }

  const drawing = createZoneDrawing({
    minLength: 3,
    create(kind, a, b) {
      zones.value[kind].push(lineToMap(map.data!, a, b))
      touched(kind)
      return { kind, index: zones.value[kind].length - 1 }
    },
    move: (ref, a, b) => setLine(ref, lineToMap(map.data!, a, b)),
    drop: removeZone,
    edit: (ref) => (editing.value = ref),
    defaultEnd: (kind, a) =>
      defaultEnd(kind, a, DEFAULT_ZONE_MM / map.data!.grid, map.data!.width, map.data!.height),
    changed: (next) => (phase.value = next),
  })
  // Erst hier, weil der erste Durchlauf `drawing` schon braucht, wenn die Karte bereits geladen ist
  watch([() => map.data, () => map.pending], syncZones, { immediate: true })

  /** Griff an die Stelle (Bildpixel) ziehen */
  function dragHandle(id: HandleId, point: Point) {
    if (!editing.value || !map.data) return
    const { kind, index } = editing.value
    const line = zones.value[kind][index]
    if (line) setLine(editing.value, moveHandle(line, id, pixelToMap(map.data, ...point)))
  }
  function toggleEditing({ kind, index }: ZoneRef) {
    drawing.cancel()
    editing.value = isEditing(kind, index) ? null : { kind, index }
  }
  function deleteZone(ref: ZoneRef) {
    drawing.cancel()
    removeZone(ref)
  }
  /** Zeichnen und Bearbeiten beenden; ein unfertiges Wandsegment entfällt. */
  function finishEditing() {
    drawing.cancel()
    editing.value = null
  }

  async function saveZones() {
    const { wall, nogo, nomop } = zones.value
    const saved = await map.run({ action: 'zones', walls: wall, zones: nogo, no_mops: nomop, extras }, msg('job.zones'))
    if (saved) dirty.value = false
  }
  async function clearZones() {
    const empty = { action: 'zones' as const, walls: [], zones: [], no_mops: [], extras }
    if (!(await map.run(empty, msg('job.zonesClear')))) return
    setTool(null)
    editing.value = null
    zones.value = noZones()
    dirty.value = false
  }
  function discardZones() {
    setTool(null)
    editing.value = null
    zones.value.clean = []
    dirty.value = false
    known = ''
  }
  /** Karte und Zonen neu laden, lokale Änderungen verwerfen. */
  function reload() {
    discardZones()
    return map.load()
  }
  /** Rückfrage, falls Zonen noch nicht gesendet sind; false, wenn sie bleiben sollen. */
  const confirmDiscard = async () =>
    !dirty.value ||
    ui.confirm({
      title: msg('dialog.discardTitle'),
      body: [msg('dialog.discardBody')],
      confirm: msg('dialog.discardConfirm'),
      danger: true,
    })
  // Auswahl und Zonen gehören zur bisherigen Karte und dürfen nie an eine andere gehen.
  watch(
    () => map.shownMap,
    (_next, previous) => {
      if (previous === null) return
      discardZones()
      zones.value = noZones()
      selected.value = []
    },
    { flush: 'sync' },
  )

  /** Escape: erst das offene Segment verwerfen, danach das Werkzeug weglegen. */
  function escape() {
    if (!drawing.cancelPending()) setTool(null)
  }

  return {
    selected, toggle, select,
    tool, zoneTool, byKeyboard, setTool, escape,
    splitPoints, splitRoom, addSplitPoint,
    zones, zoneCount, dirty, editing, isEditing, phase, drawing,
    dragHandle, toggleEditing, deleteZone, finishEditing, saveZones, clearZones, reload, confirmDiscard,
  }
})
