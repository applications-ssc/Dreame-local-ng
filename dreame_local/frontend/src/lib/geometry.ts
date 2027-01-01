import type { Line, MapGeometry, Obstacle, PathStroke, Point } from '@/api/types'

/** Kartenkoordinaten (mm) in Bildpixel; y zählt im Bild von oben. */
export function mapToPixel(map: MapGeometry, x: number, y: number): Point {
  return [(x - map.origin[0]) / map.grid, map.height - 1 - (y - map.origin[1]) / map.grid]
}

export function pixelToMap(map: MapGeometry, px: number, py: number): Point {
  return [Math.round(map.origin[0] + px * map.grid), Math.round(map.origin[1] + (map.height - 1 - py) * map.grid)]
}

export const lineToPixels = (map: MapGeometry, line: Line): Line => [
  ...mapToPixel(map, line[0], line[1]),
  ...mapToPixel(map, line[2], line[3]),
]
export const lineToMap = (map: MapGeometry, a: Point, b: Point): Line => [
  ...pixelToMap(map, ...a),
  ...pixelToMap(map, ...b),
]

/** Verschiebung auf dem Bildschirm in Bildachsen der um `rotation` Grad (gegen den Uhrzeigersinn) gedrehten Karte */
export function screenOffset(rotation: number, dx: number, dy: number): Point {
  const angle = (rotation * Math.PI) / 180
  return [dx * Math.cos(angle) - dy * Math.sin(angle), dx * Math.sin(angle) + dy * Math.cos(angle)]
}
/** Bei einer Vierteldrehung tauschen Breite und Höhe. */
export const isSideways = (rotation: number) => rotation % 180 !== 0

export const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1])
export const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value))
export const pointsAttribute = (points: Point[]) => points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ')

/** Alle Striche der genannten Arten als ein Pfad: Überlappungen werden so nicht deckender. */
export const strokesPath = (strokes: PathStroke[], ...kinds: PathStroke['kind'][]) =>
  strokes.filter(({ kind }) => kinds.includes(kind)).map(({ points }) => `M${pointsAttribute(points)}`).join('')

export interface ObstacleCluster {
  top: Obstacle
  items: Obstacle[]
  px: number
  py: number
}

/** Hindernisse mit Abstand unter `radius` zu einem Marker zusammenfassen, der wahrscheinlichste zuerst. */
export function clusterObstacles(obstacles: Obstacle[], radius: number): ObstacleCluster[] {
  const parent = obstacles.map((_, index) => index)
  const find = (index: number): number => (parent[index] === index ? index : (parent[index] = find(parent[index]!)))
  obstacles.forEach((a, i) => {
    obstacles.slice(i + 1).forEach((b, offset) => {
      if (distance([a.px, a.py], [b.px, b.py]) < radius) parent[find(i)] = find(i + 1 + offset)
    })
  })
  const groups = new Map<number, Obstacle[]>()
  obstacles.forEach((obstacle, index) => {
    const root = find(index)
    groups.set(root, [...(groups.get(root) ?? []), obstacle])
  })
  return [...groups.values()].map((group) => {
    const items = group.sort((a, b) => (b.possibility ?? 0) - (a.possibility ?? 0))
    const mean = (value: (obstacle: Obstacle) => number) => items.reduce((sum, item) => sum + value(item), 0) / items.length
    return { top: items[0]!, items, px: mean((item) => item.px), py: mean((item) => item.py) }
  })
}
