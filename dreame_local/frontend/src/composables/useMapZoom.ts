import { useElementSize, useEventListener, usePreferredReducedMotion } from '@vueuse/core'
import { computed, nextTick, onBeforeUnmount, ref, type MaybeRefOrGetter, type ShallowRef, toValue } from 'vue'
import { clamp } from '@/lib/geometry'

const STEPS = [1, 1.5, 2, 3, 4, 6, 8]
export const MAX_ZOOM = 8
const MIN_WIDTH = 120
/** Rahmen des Ausschnitts */
const BORDER = 4
const TAP_MS = 350
const DOUBLE_TAP = { ms: 320, distance: 30 }
const MOVE_THRESHOLD = 8

type Element = Readonly<ShallowRef<HTMLElement | null>>
interface Options {
  /** Größe der Karte, wie sie angezeigt wird (nach der Drehung) */
  size: MaybeRefOrGetter<{ width: number; height: number } | null>
  /** Beim Zeichnen gehört ein Finger dem Werkzeug. */
  isDrawing: () => boolean
  /** Ein zweiter Finger beendet die laufende Zeichengeste. */
  onPinch: () => void
}
interface Finger {
  x: number
  y: number
}

/**
 * Stufenloser Zoom; der Punkt unter Zeiger oder Fingern bleibt stehen. Strg oder Cmd mit Mausrad zoomt,
 * zwei Finger zoomen und verschieben, ein Finger scrollt die Seite, Doppeltippen setzt zurück.
 */
export function useMapZoom(viewport: Element, content: Element, { size, isDrawing, onPinch }: Options) {
  const box = useElementSize(viewport, undefined, { box: 'border-box' })
  const zoom = ref(1)
  const width = computed(() => {
    const map = toValue(size)
    if (!map || !box.width.value || !box.height.value) return 0
    const fit = Math.min(box.width.value - BORDER, ((box.height.value - BORDER) * map.width) / map.height)
    return Math.max(MIN_WIDTH, fit) * zoom.value
  })
  /** Bildschirmpixel je Bildpixel der Karte */
  const scale = computed(() => width.value / (toValue(size)?.width ?? 1))

  function fractionAt(x: number, y: number) {
    const rect = content.value!.getBoundingClientRect()
    return { x: (x - rect.left) / rect.width, y: (y - rect.top) / rect.height }
  }
  /** Den Kartenanteil `anchor` unter dem Bildschirmpunkt halten */
  async function zoomTo(factor: number, anchor: Finger, x: number, y: number) {
    zoom.value = clamp(factor, 1, MAX_ZOOM)
    await nextTick()
    if (!content.value || !viewport.value) return
    const rect = content.value.getBoundingClientRect()
    viewport.value.scrollLeft += rect.left + anchor.x * rect.width - x
    viewport.value.scrollTop += rect.top + anchor.y * rect.height - y
  }
  const zoomAbout = (factor: number, x: number, y: number) => content.value && zoomTo(factor, fractionAt(x, y), x, y)
  function zoomCentre(factor: number) {
    const rect = viewport.value?.getBoundingClientRect()
    if (rect) void zoomAbout(factor, rect.left + rect.width / 2, rect.top + rect.height / 2)
  }
  const zoomIn = () => zoomCentre(STEPS.find((step) => step > zoom.value * 1.01) ?? MAX_ZOOM)
  const zoomOut = () => zoomCentre([...STEPS].reverse().find((step) => step < zoom.value / 1.01) ?? 1)
  const reset = () => zoomCentre(1)

  useEventListener(
    viewport,
    'wheel',
    (event: WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return
      event.preventDefault()
      const delta = clamp(event.deltaMode === WheelEvent.DOM_DELTA_LINE ? event.deltaY * 16 : event.deltaY, -50, 50)
      void zoomAbout(zoom.value * Math.exp(-delta * 0.008), event.clientX, event.clientY)
    },
    { passive: false },
  )

  // ---- Seite mit einem Finger scrollen und auslaufen lassen
  const motion = usePreferredReducedMotion()
  let velocity = 0
  let lastMove = 0
  let frame = 0
  const scrollPage = (dy: number) => window.scrollBy({ top: -dy, behavior: 'instant' })
  function dragPage(dy: number, time: number) {
    scrollPage(dy)
    const elapsed = Math.max(1, time - lastMove)
    velocity = lastMove && elapsed < 80 ? 0.6 * velocity + 0.4 * (dy / elapsed) : 0
    lastMove = time
  }
  function stopFling() {
    cancelAnimationFrame(frame)
    velocity = lastMove = 0
  }
  function fling() {
    if (motion.value === 'reduce' || Math.abs(velocity) < 0.15) return stopFling()
    let last = performance.now()
    const step = (now: number) => {
      const elapsed = Math.min(40, now - last)
      last = now
      scrollPage(velocity * elapsed)
      velocity *= 0.95 ** (elapsed / 16)
      if (Math.abs(velocity) > 0.03) frame = requestAnimationFrame(step)
      else stopFling()
    }
    frame = requestAnimationFrame(step)
  }

  // ---- Finger
  const fingers = new Map<number, Finger>()
  let pinch: { distance: number; zoom: number; anchor: Finger } | null = null
  let drag: { y: number; from: Finger; since: number; moved: boolean } | null = null
  let lastTap: (Finger & { time: number }) | null = null
  let swallowClick = false

  function pinchState() {
    const [a, b] = [...fingers.values()]
    if (!a || !b) return null
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) || 1 }
  }
  function onTap(x: number, y: number) {
    const time = performance.now()
    const isDouble =
      lastTap && time - lastTap.time < DOUBLE_TAP.ms && Math.hypot(x - lastTap.x, y - lastTap.y) < DOUBLE_TAP.distance
    lastTap = isDouble ? null : { x, y, time }
    // Beim Zeichnen sind zwei Tipper zwei Punkte.
    if (isDouble && !isDrawing() && zoom.value > 1) {
      swallowClick = true
      reset()
    }
  }
  useEventListener(viewport, 'pointerdown', (event: PointerEvent) => {
    if (event.pointerType !== 'touch') return
    if (!fingers.size) {
      swallowClick = false
      stopFling()
    }
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY })
    const both = pinchState()
    if (both) {
      drag = null
      pinch = { distance: both.distance, zoom: zoom.value, anchor: fractionAt(both.x, both.y) }
      swallowClick = true
      onPinch()
    } else {
      const from = { x: event.clientX, y: event.clientY }
      drag = { y: from.y, from, since: performance.now(), moved: false }
    }
  })
  useEventListener(viewport, 'pointermove', (event: PointerEvent) => {
    const finger = fingers.get(event.pointerId)
    if (!finger) return
    finger.x = event.clientX
    finger.y = event.clientY
    const both = pinchState()
    if (pinch && both) void zoomTo((pinch.zoom * both.distance) / pinch.distance, pinch.anchor, both.x, both.y)
    else if (drag && !isDrawing()) {
      if (!drag.moved && Math.hypot(finger.x - drag.from.x, finger.y - drag.from.y) < MOVE_THRESHOLD) return
      drag.moved = swallowClick = true
      dragPage(finger.y - drag.y, event.timeStamp)
      drag.y = finger.y
    }
  })
  useEventListener(viewport, ['pointerup', 'pointercancel'], (event: PointerEvent) => {
    if (!fingers.delete(event.pointerId)) return
    const gesture = drag
    pinch = drag = null
    if (fingers.size) return
    setTimeout(() => (swallowClick = false), TAP_MS)
    if (!gesture || event.type !== 'pointerup') return
    if (gesture.moved) fling()
    else if (performance.now() - gesture.since < TAP_MS) onTap(event.clientX, event.clientY)
  })
  useEventListener(window, 'blur', () => {
    fingers.clear()
    pinch = drag = null
  })
  useEventListener(
    viewport,
    'click',
    (event: MouseEvent) => {
      if (!swallowClick) return
      swallowClick = false
      event.stopPropagation()
      event.preventDefault()
    },
    { capture: true },
  )
  onBeforeUnmount(stopFling)

  return { zoom, width, scale, zoomIn, zoomOut, reset }
}
