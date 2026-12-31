import { describe, expect, it } from 'vitest'
import type { Line, Point } from '@/api/types'
import { createZoneDrawing, defaultEnd, handlesOf, moveHandle, type ZoneKind, type ZoneRef } from '@/lib/zonedraw'

function setup(tool: ZoneKind) {
  const zones: { kind: ZoneKind; a: Point; b: Point }[] = []
  let edited: ZoneRef | null = null
  const drawing = createZoneDrawing({
    minLength: 2,
    create(kind, a, b) {
      zones.push({ kind, a, b })
      return { kind, index: zones.length - 1 }
    },
    move: ({ index }, a, b) => Object.assign(zones[index]!, { a, b }),
    drop(ref) {
      zones.splice(ref.index, 1)
      if (edited?.index === ref.index) edited = null
    },
    edit: (ref) => (edited = ref),
    defaultEnd: (kind, a) => defaultEnd(kind, a, 20, 200, 200),
    changed: () => {},
  })
  drawing.setTool(tool)
  const click = (point: Point, time: number) => {
    drawing.down(point, point, time)
    drawing.up(point, point, time + 50)
  }
  const drag = (from: Point, to: Point) => {
    drawing.down(from, from, 0)
    drawing.move(to, to)
  }
  return { drawing, zones, click, drag, editedIndex: () => edited?.index ?? null }
}

describe('Zonen zeichnen', () => {
  it('zieht ein Rechteck von Punkt zu Punkt auf', () => {
    const { drawing, zones, drag, editedIndex } = setup('nogo')
    drag([10, 10], [30, 30])
    drawing.move([50, 40], [50, 40])
    drawing.up([50, 40], [50, 40], 100)
    expect(zones).toEqual([{ kind: 'nogo', a: [10, 10], b: [50, 40] }])
    expect([editedIndex(), drawing.phase]).toEqual([0, 'idle'])
  })

  it('setzt mit einem Klick die Standardgröße und mit dem zweiten das Ende', () => {
    const { drawing, zones, click } = setup('nomop')
    click([10, 10], 0)
    expect(zones).toEqual([{ kind: 'nomop', a: [10, 10], b: [30, 30] }])
    expect(drawing.phase).toBe('armed')
    drawing.move([60, 70], [60, 70])
    click([60, 70], 1000)
    expect(zones).toEqual([{ kind: 'nomop', a: [10, 10], b: [60, 70] }])
    expect(drawing.phase).toBe('idle')
  })

  it('wertet eine kleine Bewegung als Klick', () => {
    const { drawing, zones, drag } = setup('nogo')
    drag([10, 10], [12, 11])
    drawing.up([12, 11], [12, 11], 40)
    expect([zones.length, zones[0]!.b, drawing.phase]).toEqual([1, [30, 30], 'armed'])
  })

  it('verkettet Wände, bis ein Doppelklick sie beendet', () => {
    const { drawing, zones, click, editedIndex } = setup('wall')
    click([10, 10], 0)
    click([50, 10], 1000)
    click([50, 60], 2000)
    expect(zones).toHaveLength(3) // zwei fertige Segmente und das offene
    click([50, 60], 2200)
    expect(zones.map(({ a, b }) => [a, b])).toEqual([[[10, 10], [50, 10]], [[50, 10], [50, 60]]])
    expect([drawing.phase, editedIndex()]).toEqual(['idle', 1])
  })

  it('setzt die Kette auch nach einer gezogenen Wand fort', () => {
    const { drawing, zones, drag } = setup('wall')
    drag([10, 10], [40, 10])
    drawing.up([40, 10], [40, 10], 80)
    expect(zones).toHaveLength(2)
    expect([zones[0]!.b, zones[1]!.a, drawing.phase]).toEqual([[40, 10], [40, 10], 'armed'])
  })

  it('verwirft beim Weglegen nur ein unfertiges Wandsegment', () => {
    const wall = setup('wall')
    wall.click([10, 10], 0)
    wall.click([50, 10], 1000)
    wall.drawing.setTool(null)
    expect(wall.zones).toHaveLength(1)
    const area = setup('clean')
    area.click([10, 10], 0)
    area.drawing.setTool(null)
    expect(area.zones).toHaveLength(1)
  })

  it('bricht das Ziehen ab, wenn ein zweiter Finger dazukommt', () => {
    const { drawing, zones, drag } = setup('clean')
    drag([10, 10], [40, 40])
    drawing.abort()
    expect([zones.length, drawing.phase]).toEqual([0, 'idle'])
  })

  it('verwirft mit Escape das offene Wandsegment, aber keine Fläche', () => {
    const wall = setup('wall')
    wall.click([10, 10], 0)
    wall.click([50, 10], 1000)
    expect(wall.drawing.cancelPending()).toBe(true)
    expect([wall.zones.length, wall.editedIndex()]).toEqual([1, 0])
    expect(wall.drawing.cancelPending()).toBe(false)
    const area = setup('nogo')
    area.click([10, 10], 0)
    expect(area.drawing.cancelPending()).toBe(false)
    expect(area.zones).toHaveLength(1)
  })
})

describe('Griffe', () => {
  const line: Line = [1, 2, 5, 8]

  it('liegen an vier Ecken oder zwei Wandenden', () => {
    expect(handlesOf(line, 'nogo').map((handle) => handle.point)).toEqual([[1, 2], [5, 8], [1, 8], [5, 2]])
    expect(handlesOf(line, 'wall')).toHaveLength(2)
  })
  it('bewegen nur ihre Ecke', () => {
    expect(moveHandle(line, 'startEnd', [9, 9])).toEqual([9, 2, 5, 9])
    expect(moveHandle(line, 'endStart', [9, 9])).toEqual([1, 9, 9, 8])
    expect(moveHandle(line, 'start', [0, 0])).toEqual([0, 0, 5, 8])
  })
  it('Standardgröße bleibt am Rand auf der Karte', () => {
    expect(defaultEnd('nogo', [190, 190], 20, 200, 200)).toEqual([170, 170])
    expect(defaultEnd('wall', [190, 10], 20, 200, 200)).toEqual([170, 10])
  })
})
