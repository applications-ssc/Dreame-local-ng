import { useEventListener } from '@vueuse/core'
import { computed, nextTick, ref, shallowRef, watch, type ShallowRef } from 'vue'
import type { Point } from '@/api/types'
import { clamp, distance, screenOffset } from '@/lib/geometry'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useUiStore } from '@/stores/ui'

const DRAG_DISTANCE = 6
const ARROWS: Record<string, Point> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }

/** Zeichnen auf der Karte mit Maus, Finger oder Tastatur; Punkte sind Bildpixel der Karte. */
export function useMapDrawing(overlay: Readonly<ShallowRef<SVGSVGElement | null>>) {
  const map = useMapStore()
  const editor = useEditorStore()
  const ui = useUiStore()

  const isDrawing = computed(() => editor.tool !== null)
  const pointer = shallowRef<Point | null>(null)
  const cursor = shallowRef<Point>([0, 0])
  const hasFocus = ref(false)
  /** Fadenkreuz der Tastaturbedienung */
  const crosshair = computed(() => (isDrawing.value && editor.byKeyboard && hasFocus.value ? cursor.value : null))
  /** Vorläufiges Ende der Teilungslinie */
  const tip = computed(() => crosshair.value ?? pointer.value)

  function inMap([x, y]: Point): Point {
    return [clamp(x, 0, map.data?.width ?? 0), clamp(y, 0, map.data?.height ?? 0)]
  }
  function toMapPoint(event: PointerEvent): Point {
    const matrix = overlay.value!.getScreenCTM()!.inverse()
    const { x, y } = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix)
    return inMap([x, y])
  }
  const toScreenPoint = (event: PointerEvent): Point => [event.clientX, event.clientY]

  watch(
    () => editor.tool,
    async (tool) => {
      pointer.value = null
      if (!tool || !editor.byKeyboard || !map.data) return
      cursor.value = [map.data.width / 2, map.data.height / 2]
      await nextTick()
      overlay.value?.focus({ preventScroll: true })
    },
  )

  // ---- Zeiger
  let split: { point: Point; screen: Point; dragged: boolean } | null = null
  useEventListener(overlay, 'pointerdown', (event: PointerEvent) => {
    if (!isDrawing.value || !event.isPrimary || event.button !== 0) return
    editor.byKeyboard = false
    overlay.value!.setPointerCapture(event.pointerId)
    if (editor.zoneTool) editor.drawing.down(toMapPoint(event), toScreenPoint(event), event.timeStamp)
    else split = { point: toMapPoint(event), screen: toScreenPoint(event), dragged: false }
  })
  useEventListener(overlay, 'pointermove', (event: PointerEvent) => {
    if (!isDrawing.value || !event.isPrimary) return
    const point = toMapPoint(event)
    editor.byKeyboard = false
    cursor.value = pointer.value = point
    if (editor.zoneTool) editor.drawing.move(point, toScreenPoint(event))
    else if (split && !split.dragged && distance(toScreenPoint(event), split.screen) > DRAG_DISTANCE) {
      split.dragged = true
      editor.splitPoints = [split.point]
    }
  })
  useEventListener(overlay, 'pointerup', (event: PointerEvent) => {
    if (!isDrawing.value || !event.isPrimary) return
    if (editor.zoneTool) editor.drawing.up(toMapPoint(event), toScreenPoint(event), event.timeStamp)
    else if (split) void editor.addSplitPoint(toMapPoint(event))
    split = null
    if (event.pointerType === 'touch') pointer.value = null
  })
  function abort() {
    if (split?.dragged) editor.splitPoints = []
    split = null
    editor.drawing.abort()
  }
  useEventListener(overlay, 'pointercancel', abort)
  useEventListener(overlay, 'pointerleave', () => (pointer.value = null))
  useEventListener(overlay, 'contextmenu', (event: MouseEvent) => {
    if (!editor.zoneTool) return
    event.preventDefault()
    editor.drawing.cancelPending()
  })

  // ---- Tastatur
  useEventListener(overlay, ['focus', 'blur'], (event: FocusEvent) => (hasFocus.value = event.type === 'focus'))
  useEventListener(overlay, 'keydown', (event: KeyboardEvent) => {
    if (!isDrawing.value || !map.data) return
    const arrow = ARROWS[event.key]
    if (!arrow && event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    editor.byKeyboard = true
    if (arrow) {
      const step = map.data.width / (event.shiftKey ? 20 : 100)
      const [dx, dy] = screenOffset(map.rotation, arrow[0] * step, arrow[1] * step)
      cursor.value = inMap([cursor.value[0] + dx, cursor.value[1] + dy])
      if (editor.phase === 'armed') editor.drawing.move(cursor.value, cursor.value)
    } else if (editor.zoneTool) {
      const time = performance.now()
      editor.drawing.down(cursor.value, cursor.value, time)
      editor.drawing.up(cursor.value, cursor.value, time)
    } else void editor.addSplitPoint(cursor.value)
  })
  useEventListener(document, 'keydown', (event: KeyboardEvent) => {
    if (event.key === 'Escape' && isDrawing.value && !ui.dialog) editor.escape()
  })

  return { isDrawing, crosshair, tip, toMapPoint, abort }
}
