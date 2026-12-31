import { describe, expect, it } from 'vitest'
import type { Obstacle } from '@/api/types'
import { clusterObstacles, mapToPixel, pixelToMap, screenOffset } from '@/lib/geometry'
import { mapData } from '../helpers'

it('rechnet zwischen Karte und Bild verlustfrei um', () => {
  const map = mapData({ origin: [-500, 200], grid: 50, height: 100 })
  expect(mapToPixel(map, -500, 200)).toEqual([0, 99])
  expect(pixelToMap(map, ...mapToPixel(map, 1000, 700))).toEqual([1000, 700])
})

it.each([
  [0, [1, 0]],
  [90, [0, 1]],
  [180, [-1, 0]],
  [270, [0, -1]],
])('folgt bei %i° Drehung dem Bildschirm', (rotation, expected) => {
  expect(screenOffset(rotation, 1, 0).map(Math.round).map((value) => value + 0)).toEqual(expected)
})

describe('Hindernisse', () => {
  const at = (px: number, possibility: number): Obstacle => ({ px, py: 0, type: 'wire', code: 1, possibility })

  it('fasst Ketten naher Hindernisse zusammen, das wahrscheinlichste zuerst', () => {
    const clusters = clusterObstacles([at(0, 10), at(4, 90), at(8, 20), at(50, 5)], 5)
    expect(clusters.map(({ top, items, px }) => [top.possibility, items.length, px])).toEqual([[90, 3, 4], [5, 1, 50]])
  })
})
