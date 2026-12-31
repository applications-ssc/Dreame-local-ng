import { afterEach, expect, it, vi } from 'vitest'
import * as api from '@/api'
import { reasonOf } from '@/i18n/reason'
import { serve } from './helpers'

afterEach(() => api.useRobotIdFrom(() => ''))

it('nennt in jeder Anfrage den gewählten Roboter und bleibt relativ', async () => {
  const sent = serve(() => ({ ok: true, state: 1 }))
  api.useRobotIdFrom(() => '1 2')
  await api.getState(false)
  await api.getMap('live')
  await api.getRobotPosition('saved')
  await api.sendCommand({ action: 'start' })
  await api.sendRoomAction({ action: 'merge', ids: [1, 2] })
  await api.getShortcuts()
  await api.sendShortcutAction({ action: 'start', id: 32 })
  await api.getBackups()
  await api.getDiagnostics()
  await api.checkMap()
  const urls = [...sent.map(({ url }) => url), api.mapImageUrl('a b&c', 'saved', true), api.backupImageUrl('100', 'f', 'm')]
  for (const url of urls) expect(url).toMatch(/^api\/[^?]+\?(.*&)?did=1\+2$/)
  expect(urls[0]).toBe('api/state?props=0&did=1+2')
  expect(sent[3]).toMatchObject({ method: 'POST', body: { action: 'start' } })
  expect(urls.at(-2)).toBe('api/map.png?v=a+b%26c&view=saved&hidden=1&did=1+2')
})

it.each([
  [{ ok: false, error: 'Grund', code: 'no_map' }, { key: 'error.no_map', params: {}, count: undefined }],
  [{ ok: false, error: 'Neuer Grund', code: 'gibt_es_noch_nicht' }, 'Neuer Grund'],
  [{ ok: false, error: 'Nur Text' }, 'Nur Text'],
  [{ ok: false }, { key: 'error.rejected', params: {}, count: undefined }],
])('erklärt die Ablehnung %j', async (answer, reason) => {
  serve(() => answer)
  expect(reasonOf(await api.sendCommand({ action: 'x' }).catch((error) => error))).toEqual(reason)
})

it('unterscheidet Netzfehler, HTTP-Fehler und unlesbare Antworten', async () => {
  const codeOf = () => api.getBackups().catch((error) => error.code)
  vi.stubGlobal('fetch', async () => Promise.reject(new TypeError('weg')))
  expect(await codeOf()).toBe('network')
  vi.stubGlobal('fetch', async () => new Response('<html>', { status: 502 }))
  expect(await codeOf()).toBe('http')
  vi.stubGlobal('fetch', async () => new Response('<html>'))
  expect(await codeOf()).toBe('invalid_response')
})
