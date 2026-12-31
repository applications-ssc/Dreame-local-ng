import { expect, it, vi } from 'vitest'
import { useRobotStore } from '@/stores/robot'
import { robotState, serve } from '../helpers'

it('behält die neueste Antwort und bei einem Fehler den letzten Stand', async () => {
  const waiting: ((answer: unknown) => void)[] = []
  serve(() => new Promise((resolve) => waiting.push(resolve)))
  const robot = useRobotStore()
  const slow = robot.refresh()
  const quick = robot.refresh()
  waiting[1]!(robotState({ state: 'NEU' }))
  await quick
  waiting[0]!(robotState({ state: 'ALT' })) // kommt zu spät, zählt nicht
  await slow
  expect([robot.state?.state, robot.connection]).toEqual(['NEU', 'online'])

  const invalid = robot.refresh()
  waiting[2]!({ unerwartet: 1 })
  await invalid
  expect([robot.state?.state, robot.connection]).toEqual(['NEU', 'lost'])
})

it('merkt sich den ersten Roboter für alle weiteren Anfragen', async () => {
  const sent = serve(() => robotState({ did: 'B' }))
  const robot = useRobotStore()
  await robot.refresh()
  await robot.refresh()
  expect(sent.map(({ url }) => url)).toEqual(['api/state?props=0', 'api/state?props=0&did=B'])
})

it('lässt Raumwerte bei eingeschaltetem CleanGenius nicht gelten', async () => {
  const robot = useRobotStore()
  robot.state = robotState({ customized_cleaning: true, cleangenius: 'on' })
  expect(robot.customizedOn).toBe(false)
  robot.state = robotState({ customized_cleaning: true, cleangenius: 'off' })
  expect(robot.customizedOn).toBe(true)
})

it('holt nach einem Befehl den neuen Stand', async () => {
  vi.useFakeTimers()
  const sent = serve(({ method }) => (method === 'POST' ? { ok: true } : robotState()))
  const done = useRobotStore().command({ action: 'locate' }, 'Finden')
  await vi.runAllTimersAsync()
  expect(await done).toBe(true)
  expect(sent.map(({ method }) => method)).toEqual(['POST', 'GET'])
  vi.useRealTimers()
})
