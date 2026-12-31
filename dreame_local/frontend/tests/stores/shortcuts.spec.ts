import { expect, it } from 'vitest'
import type { Shortcut, ShortcutOverview } from '@/api/types'
import { useShortcutsStore } from '@/stores/shortcuts'
import { room, serve } from '../helpers'

const shortcut = {
  id: 32, name: 'Alles im Erdgeschoss', extra: false,
  rooms: [{ id: 2, suction: 'max', water: 'low', times: 2, mode: 'mopping', extra: [1, 7] }],
} as unknown as Shortcut
const overview = {
  ok: true, items: [shortcut], rooms: [room(1), room(2), room(3, {}, { hidden: true })],
  options: { suction: ['standard', 'max'], water: ['low', 'medium'], modes: ['sweeping', 'mopping'] },
} as unknown as ShortcutOverview

it('bietet gewählte Räume zuerst an und lässt ausgeblendete weg', () => {
  const store = useShortcutsStore()
  store.overview = overview
  store.edit(shortcut)
  expect(store.draft?.rooms.map(({ id, included }) => [id, included])).toEqual([[2, true], [1, false]])
  expect(store.draft?.rooms[1]).toMatchObject({ suction: 'standard', water: 'medium', times: 1, mode: 'sweeping' })
})

it('speichert nur gewählte Räume und behält deren Zusatzwerte', async () => {
  const sent = serve(({ method }) => (method === 'POST' ? { ok: true } : overview))
  const store = useShortcutsStore()
  store.overview = overview
  store.edit(shortcut)
  await store.saveDraft()
  expect(sent[0]?.body).toEqual({ action: 'save', id: 32, name: shortcut.name, rooms: shortcut.rooms })
  expect(store.draft).toBeNull()
})

it('kürzt den Namen einer Kopie auf die erlaubte Länge', async () => {
  const sent = serve(({ method }) => (method === 'POST' ? { ok: true } : overview))
  await useShortcutsStore().duplicate(shortcut)
  expect(sent[0]?.body).toMatchObject({ id: null, name: 'Alles im Erdge (DUP)' })
})
