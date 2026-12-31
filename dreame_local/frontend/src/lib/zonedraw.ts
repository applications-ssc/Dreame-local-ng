/**
 * Zeichensteuerung für Zonen und Wände, ohne DOM. Punkte sind Bildpixel der Karte, Bildschirmpunkte
 * dienen nur für Schwellen und Doppelklick.
 */
import type { Line, Point } from '@/api/types'
import { distance } from './geometry'

const DRAG_DISTANCE = 6
const DOUBLE_CLICK_MS = 400
const DOUBLE_CLICK_DISTANCE = 14

export const ZONE_KINDS = ['nogo', 'nomop', 'wall', 'clean'] as const
export type ZoneKind = (typeof ZONE_KINDS)[number]
export interface ZoneRef {
  kind: ZoneKind
  index: number
}
export type DrawPhase = 'idle' | 'down' | 'drag' | 'armed' | 'armedDown'

/** Anbindung an die Zonenlisten */
export interface DrawTarget {
  minLength: number
  create(kind: ZoneKind, a: Point, b: Point): ZoneRef
  move(ref: ZoneRef, a: Point, b: Point): void
  drop(ref: ZoneRef): void
  edit(ref: ZoneRef): void
  defaultEnd(kind: ZoneKind, a: Point): Point
  changed(phase: DrawPhase): void
}

export function createZoneDrawing(target: DrawTarget) {
  let kind: ZoneKind | null = null
  let phase: DrawPhase = 'idle'
  let ref: ZoneRef | null = null
  let start: Point = [0, 0]
  let downAt: Point = [0, 0]
  let last: { time: number; screen: Point; ref: ZoneRef } | null = null

  const changed = () => target.changed(phase)
  const isPending = () => phase === 'drag' || phase === 'armed' || phase === 'armedDown'

  function arm(at: Point) {
    start = at
    ref = target.create(kind!, at, target.defaultEnd(kind!, at))
    phase = 'armed'
    target.edit(ref)
  }
  function dropPending() {
    if (ref) target.drop(ref)
    ref = null
  }
  function finish() {
    phase = 'idle'
    ref = null
    last = null
  }
  function commit(point: Point, time: number, screen: Point) {
    const end = distance(start, point) < target.minLength ? target.defaultEnd(kind!, start) : point
    target.move(ref!, start, end)
    target.edit(ref!)
    last = { time, screen, ref: ref! }
    // Wände bilden einen Linienzug: Das Ende ist der Anfang der nächsten.
    if (kind === 'wall') arm(end)
    else {
      ref = null
      phase = 'idle'
    }
    changed()
  }

  /** Zeichnen beenden: Ein unfertiges Wandsegment entfällt, eine Fläche behält ihre Standardgröße. */
  function cancel() {
    if (phase === 'drag' || (kind === 'wall' && isPending())) {
      dropPending()
      if (kind === 'wall' && last) target.edit(last.ref)
    }
    finish()
    changed()
  }

  return {
    get phase() {
      return phase
    },
    cancel,
    setTool(next: ZoneKind | null) {
      cancel()
      kind = next
    },
    /** Rechtsklick oder Escape: nur das offene Wandsegment verwerfen. Liefert true, wenn es eines gab. */
    cancelPending() {
      if (kind !== 'wall' || !isPending()) return false
      cancel()
      return true
    },
    /** Geste abbrechen, z. B. durch einen zweiten Finger; Gesetztes bleibt. */
    abort() {
      if (phase === 'drag') dropPending()
      if (phase === 'down' || phase === 'drag') phase = 'idle'
      else if (phase === 'armedDown') phase = 'armed'
      changed()
    },
    down(point: Point, screen: Point, time: number) {
      if (!kind) return
      downAt = screen
      if (phase !== 'armed') {
        phase = 'down'
        start = point
        return
      }
      const isDoubleClick =
        last && time - last.time < DOUBLE_CLICK_MS && distance(screen, last.screen) < DOUBLE_CLICK_DISTANCE
      if (kind === 'wall' && isDoubleClick) cancel()
      else phase = 'armedDown'
    },
    move(point: Point, screen: Point) {
      if (phase === 'down') {
        if (distance(screen, downAt) <= DRAG_DISTANCE) return
        ref = target.create(kind!, start, point)
        phase = 'drag'
        target.edit(ref)
      } else if (isPending()) target.move(ref!, start, point)
      else return
      changed()
    },
    up(point: Point, screen: Point, time: number) {
      if (phase === 'down') {
        arm(start)
        changed()
      } else if (phase === 'drag' || phase === 'armedDown') commit(point, time, screen)
    },
  }
}

export type HandleId = 'start' | 'end' | 'startEnd' | 'endStart'
export interface Handle {
  id: HandleId
  point: Point
}

/** Griffe in Kartenkoordinaten: vier Ecken einer Fläche oder zwei Enden einer Wand. */
export function handlesOf([x1, y1, x2, y2]: Line, kind: ZoneKind): Handle[] {
  const ends: Handle[] = [
    { id: 'start', point: [x1, y1] },
    { id: 'end', point: [x2, y2] },
  ]
  if (kind === 'wall') return ends
  return [...ends, { id: 'startEnd', point: [x1, y2] }, { id: 'endStart', point: [x2, y1] }]
}

export function moveHandle([x1, y1, x2, y2]: Line, id: HandleId, [x, y]: Point): Line {
  const moved: Record<HandleId, Line> = {
    start: [x, y, x2, y2],
    end: [x1, y1, x, y],
    startEnd: [x, y1, x2, y],
    endStart: [x1, y, x, y2],
  }
  return moved[id]
}

/** Standardende nach einem einfachen Klick: nach rechts (Wand) oder rechts unten, am Rand gespiegelt. */
export function defaultEnd(kind: ZoneKind, [x, y]: Point, size: number, width: number, height: number): Point {
  const endX = x + size <= width ? x + size : x - size
  if (kind === 'wall') return [endX, y]
  return [endX, y + size <= height ? y + size : y - size]
}
