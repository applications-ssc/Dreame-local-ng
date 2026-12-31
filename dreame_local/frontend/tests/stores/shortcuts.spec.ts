import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { Shortcut, ShortcutOverview } from '@/api/types'
import ShortcutCard from '@/components/shortcuts/ShortcutCard.vue'
import { i18n } from '@/i18n'
import { msg } from '@/lib/text'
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

describe('mehrere Karten', () => {
  const upstairs = { ...shortcut, id: 33, map_id: 26 }
  const several = {
    ...overview, items: [shortcut, upstairs],
    rooms_by_map: { 24: [room(1), room(2)], 26: [room(2, {}, { name: 'Büro' }), room(5)] },
    maps: { ids: [24, 26], current: 24, items: [{ id: 24, name: 'EG', angle: 0 }, { id: 26, name: '', angle: 0 }] },
  } as unknown as ShortcutOverview

  it('nennt Räume und Karte der Raumliste', () => {
    const store = useShortcutsStore()
    store.overview = several
    expect([store.nameOf(2, store.mapOf(upstairs)), store.nameOf(2, store.mapOf(shortcut))]).toEqual(['Büro', 'Raum 2'])
    // Namen einer anderen Karte wären falsch
    expect(store.nameOf(2, store.mapOf({ map_id: 99 }))).toEqual(msg('room.unnamed', { id: 2 }))
    const card = mount(ShortcutCard, { props: { shortcut: upstairs }, global: { plugins: [i18n] } })
    expect(card.text()).toContain('Büro')
    expect(card.text()).toContain('Map 26')
    store.edit(upstairs)
    expect(store.draft?.rooms.map(({ id }) => id)).toEqual([2, 5])
  })

  it('behält ohne Kartenauswahl die Räume der einzigen Karte', () => {
    const store = useShortcutsStore()
    store.overview = { ...several, maps: { ids: [24], current: 24, items: [] } }
    expect(store.nameOf(2, store.mapOf({ map_id: 7 }))).toBe('Raum 2')
  })

  it('legt neue Raumlisten für die gewählte Karte an', async () => {
    const sent = serve(({ method }) => (method === 'POST' ? { ok: true } : several))
    const store = useShortcutsStore()
    store.overview = several
    store.edit(null)
    expect([store.draft?.mapId, store.draft?.rooms.map(({ id }) => id)]).toEqual([24, [1, 2]])
    store.setDraftMap(26)
    expect(store.draft?.rooms.map(({ id, included }) => [id, included])).toEqual([[2, false], [5, false]])
    store.draft!.name = 'Oben'
    store.draft!.rooms[1]!.included = true
    await store.saveDraft()
    expect(sent[0]?.body).toMatchObject({ id: null, map_id: 26, rooms: [{ id: 5 }] })
    await store.duplicate(upstairs)
    expect(sent[2]?.body).toMatchObject({ id: null, map_id: 26 })
  })
})
