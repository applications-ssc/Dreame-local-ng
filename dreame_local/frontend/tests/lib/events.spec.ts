import { expect, it } from 'vitest'
import type { RobotEvent } from '@/api/types'
import { groupEvents, groupText } from '@/lib/events'
import { expandJson } from '@/lib/json'

const event = (kind: string, did: string, id: number, extra = {}) => ({ ts: '10:00', kind, did, id, ...extra }) as RobotEvent

it('trennt Ergebnisse zweier Roboter mit gleicher ID', () => {
  const groups = groupEvents([
    event('command_result', 'B', 7), event('command_result', 'A', 7), event('command', 'B', 7), event('command', 'A', 7),
  ])
  expect(groups.map((group) => [group.event.did, group.results.map((result) => result.did)])).toEqual([
    ['B', ['B']],
    ['A', ['A']],
  ])
})

it('kopiert ein Ergebnis eingerückt unter seinem Befehl', () => {
  const [group] = groupEvents([event('command_result', 'A', 1, { code: 0 }), event('command', 'A', 1)])
  expect(groupText(group!)).toBe('10:00 command {"did":"A","id":1}\n  └> 10:00 command_result {"did":"A","id":1,"code":0}')
})

it('löst nur Zeichenketten auf, die JSON-Objekte oder -Arrays enthalten', () => {
  expect(expandJson({ a: '{"b":"[1]"}', c: '{kaputt}', d: '12', e: null })).toEqual({ a: { b: [1] }, c: '{kaputt}', d: '12', e: null })
})
