import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  adjacent, floorValue, moveInOrder, NEEDS_ACTIVE_MAP, orderedIds, orderRanks, orderValue, parseFloor, roomValue, sortRooms, wetnessBand,
} from '@/lib/rooms'
import { room } from '../helpers'

describe('Reihenfolge', () => {
  const rooms = [
    room(1, { order_map: 3 }, { name: 'Bad 10' }),
    room(2, { order_map: 1 }, { name: 'bad 2' }),
    room(3, {}, { name: 'Zimmer' }),
  ]
  const sorted = (...[key, direction]: ['order' | 'name' | 'id', 'asc' | 'desc']) =>
    sortRooms(rooms, key, direction, orderValue, (entry) => entry.name).map((entry) => entry.id)

  it('stellt Räume ohne Rang in beiden Richtungen ans Ende', () => {
    expect(sorted('order', 'asc')).toEqual([2, 1, 3])
    expect(sorted('order', 'desc')).toEqual([1, 2, 3])
  })
  it('sortiert Namen mit Zahlen natürlich', () => expect(sorted('name', 'asc')).toEqual([2, 1, 3]))
  it('zählt nur Räume mit Rang', () => {
    expect([...orderRanks(rooms, orderValue)]).toEqual([[2, 1], [1, 2]])
    expect(orderedIds(rooms, orderValue)).toEqual([2, 1])
  })
  it('lässt ausgeblendete Räume beim Verschieben an ihrem Platz', () => {
    // 9 ist ausgeblendet; 3 wandert vor 1.
    expect(moveInOrder([1, 9, 2, 3], [3, 1, 2], 3)).toEqual([3, 1, 9, 2])
    expect(moveInOrder([1, 9, 2, 3], [2, 3, 1], 1)).toEqual([9, 2, 3, 1])
  })
})

describe('Raumwerte', () => {
  it('liest sie aus cleanset und Attributen', () => {
    const kitchen = room(1, { cleanset: [3, 16, 2, 1, 1], wetness: 20 })
    expect((['suction', 'times', 'mode', 'wetness', 'route'] as const).map((key) => roomValue(kitchen, key))).toEqual([
      3, 2, 1, 20, null,
    ])
  })
  it('ordnet die Feuchtigkeit den Bändern der App zu', () => {
    expect([1, 5, 6, 26, 27, 32].map(wetnessBand)).toEqual(['low', 'low', 'medium', 'medium', 'high', 'high'])
  })
  it('kennt die Richtung nur bei Holz', () => {
    expect(floorValue({ floor_code: 1, direction_code: 1 })).toBe('1_1')
    expect(floorValue({ floor_code: 2, direction_code: 1 })).toBe('2_0')
    expect(floorValue({ floor_code: 99 })).toBeNull()
    expect(parseFloor('1_1')).toEqual({ material: 1, direction: 1 })
  })
})

it('kennt Nachbarschaft auch, wenn sie nur einseitig eingetragen ist', () => {
  const rooms = [room(1, {}, { nei: [2] }), room(2), room(3)]
  expect([adjacent(rooms, 2, 1), adjacent(rooms, 1, 3), adjacent(rooms, 2, 3)]).toEqual([true, false, null])
})

it('sperrt auf fremden Karten dieselben Aktionen wie der Server', () => {
  const server = readFileSync('../app/robot_actions.py', 'utf-8').match(/CURRENT_MAP_ONLY = \{(.*?)\}/)![1]!
  expect([...NEEDS_ACTIVE_MAP].sort()).toEqual([...server.matchAll(/"(\w+)"/g)].map(([, name]) => name).sort())
})
