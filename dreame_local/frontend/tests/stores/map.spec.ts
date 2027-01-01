import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import type { RoomAction } from '@/api/types'
import InactiveMapNotice from '@/components/map/InactiveMapNotice.vue'
import MapPanel from '@/components/map/MapPanel.vue'
import MapSelect from '@/components/map/MapSelect.vue'
import { useRoomActions } from '@/composables/useRoomActions'
import { i18n } from '@/i18n'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'
import { useUiStore } from '@/stores/ui'
import { mapData, robotState, room, serve } from '../helpers'

describe('Karte', () => {
  it('sperrt Änderungen in der Live-Ansicht', async () => {
    const sent = serve(() => ({ ok: true }))
    const map = useMapStore()
    map.data = mapData({ view: 'live' })
    expect(await map.run({ action: 'merge', ids: [1, 2] }, 'Zusammenführen')).toBe(false)
    expect(sent).toEqual([])
    expect(useUiStore().toasts[0]?.kind).toBe('warn')
  })

  it('zeigt eine gesendete Reihenfolge, bis die Karte eine neue liefert', async () => {
    serve(() => ({ ok: true }))
    const map = useMapStore()
    map.data = mapData({ rooms: [room(1, { order_map: 1 }), room(2, { order_map: 2 })] })
    await map.setOrder([2, 1])
    expect(map.rooms.map(map.orderOf)).toEqual([2, 1])
    map.data = mapData({ rooms: [room(1, { order_map: 7 }), room(2, { order_map: 5 })] })
    expect(map.rooms.map(map.orderOf)).toEqual([7, 5])
  })

  it('nimmt eine abgelehnte Reihenfolge zurück', async () => {
    serve(() => ({ ok: false, code: 'order_mismatch' }))
    const map = useMapStore()
    map.data = mapData({ rooms: [room(1, { order_map: 1 }), room(2, { order_map: 2 })] })
    await map.setOrder([2, 1])
    expect(map.rooms.map(map.orderOf)).toEqual([1, 2])
  })

  it('lädt das Bild nur bei geändertem Stand neu', () => {
    const map = useMapStore()
    map.data = mapData()
    const before = map.imageUrl
    map.data = mapData({ zones: { rect: [[1, 2, 3, 4]] } })
    expect(map.imageUrl).toBe(before)
    map.data = mapData({ mtime: 2 })
    expect(map.imageUrl).not.toBe(before)
  })

  it('meldet, wenn die neue Karte da ist', async () => {
    const map = useMapStore()
    map.data = mapData()
    serve(({ method }) => (method === 'POST' ? { ok: true } : mapData({ mtime: 2 })))
    await map.run({ action: 'rename', id: 1, name: 'Bad' }, 'Umbenennen')
    expect(map.pending).not.toBeNull()
    await map.load()
    expect(map.pending).toBeNull()
  })
})

describe('Mehrere Karten', () => {
  const maps = {
    ids: [24, 26], current: 24,
    items: [{ id: 24, name: 'EG', angle: 0 }, { id: 26, name: 'OG', angle: 90 }],
  }
  const ground = (extra = {}) => mapData({ maps, ...extra })
  const upstairs = (extra = {}) => mapData({ maps, map_id: 26, map_name: 'OG', active: false, ...extra })
  /** Server mit beiden Karten: antwortet mit der Karte aus `map=` */
  const serveMaps = () =>
    serve(({ url, method }) => (method === 'POST' ? { ok: true } : url.includes('map=26') ? upstairs() : ground()))

  it('zeigt eine andere Karte, ohne dem Roboter etwas zu senden', async () => {
    const sent = serveMaps()
    const map = useMapStore()
    await map.load()
    const select = mount(MapSelect, { global: { plugins: [i18n] } })
    await select.get('select').setValue('1')
    await flushPromises()
    expect(sent.map(({ method }) => method)).toEqual(['GET', 'GET'])
    expect(sent[1]?.url).toBe('api/rooms?view=saved&map=26')
    expect([map.mapId, map.isInactive, useSettingsStore().mapId]).toEqual([26, true, 26])
    expect(map.imageUrl).toContain('map=26')
    await map.trackRobot()
    expect(sent[2]?.url).toBe('api/robot?view=saved&map=26')
    await select.get('select').setValue('0')
    await flushPromises()
    expect([map.mapId, useSettingsStore().mapId]).toEqual([24, null])
  })

  it('ändert die angezeigte Karte, nicht die des Roboters', async () => {
    const sent = serveMaps()
    const map = useMapStore()
    map.data = upstairs()
    await map.run({ action: 'rename', id: 1, name: 'Bad' }, 'Umbenennen')
    expect(sent[0]?.body).toEqual({ action: 'rename', id: 1, name: 'Bad', map_id: 26 })
    const panel = mount(MapPanel, { global: { plugins: [i18n] } })
    await panel.findAll('button').at(-1)!.trigger('click')
    const ui = useUiStore()
    expect(ui.dialog?.input?.value).toBe('OG')
    ui.answer('Oben')
    await flushPromises()
    expect(sent[1]?.body).toEqual({ action: 'rename_map', map_id: 26, name: 'Oben' })
    await map.run({ action: 'save_map' }, 'Speichern') // meint die geladene Karte des Roboters
    expect(sent[2]?.body).toEqual({ action: 'save_map' })
  })

  it('sperrt Aktionen, die der Roboter auf seine eigene Karte anwenden würde', async () => {
    const sent = serveMaps()
    const map = useMapStore()
    map.data = upstairs()
    for (const action of [
      { action: 'clean', ids: [1], times: {}, params: {} },
      { action: 'zone_clean', areas: [] },
      { action: 'hide_room', id: 1, hidden: true },
      { action: 'zones', walls: [], zones: [], no_mops: [], extras: { nocpt: [], addcpt: [] } },
      { action: 'set_order', ids: [1] },
      { action: 'set_cleanset', rooms: {} },
    ] as RoomAction[]) expect([action.action, await map.run(action, 'x')]).toEqual([action.action, false])
    expect(sent).toEqual([])
    expect(useUiStore().toasts.at(-1)?.kind).toBe('warn')
  })

  it('aktiviert die angezeigte Karte erst nach Rückfrage', async () => {
    const sent = serveMaps()
    const map = useMapStore()
    map.data = ground()
    const notice = mount(InactiveMapNotice, { global: { plugins: [i18n] } })
    expect(notice.find('button').exists()).toBe(false)
    map.data = upstairs()
    await nextTick()
    await notice.get('button').trigger('click')
    expect(sent).toEqual([])
    useUiStore().answer('')
    await flushPromises()
    expect(sent[0]?.body).toEqual({ action: 'select_map', map_id: 26 })
  })

  it('kehrt zur Karte des Roboters zurück, wenn die gewählte verschwindet', async () => {
    serve(({ url }) => (url.includes('map=') ? { ok: false, code: 'unknown_map', params: { id: 26 } } : ground()))
    const settings = useSettingsStore()
    settings.mapId = 26
    const map = useMapStore()
    await map.load()
    expect([settings.mapId, map.mapId, map.status]).toEqual([null, 24, 'ready'])
  })

  it('nimmt beim Wechsel nichts von der alten Karte mit', async () => {
    serveMaps()
    const map = useMapStore()
    const editor = useEditorStore()
    const ui = useUiStore()
    map.data = ground({ zones: { rect: [[0, 0, 1000, 1000]] }, rooms: [room(1, { order_map: 1 }), room(2, { order_map: 2 })] })
    await nextTick()
    await map.setOrder([2, 1])
    await map.run({ action: 'rename', id: 1, name: 'Bad' }, 'Umbenennen')
    editor.select([1, 2])
    editor.deleteZone({ kind: 'nogo', index: 0 })
    const renaming = useRoomActions().rename(1, 'Raum 1')
    map.data = upstairs({ zones: { rect: [[5, 5, 9, 9]] } })
    await renaming
    await nextTick()
    expect([map.sentOrder, map.pending, ui.dialog, editor.selected, editor.dirty]).toEqual([null, null, null, [], false])
    expect(editor.zones.nogo).toEqual([[5, 5, 9, 9]])
  })
})

describe('Auswahl', () => {
  it('verliert Räume, die es nicht mehr gibt oder die ausgeblendet sind', async () => {
    const map = useMapStore()
    const editor = useEditorStore()
    map.data = mapData({ rooms: [room(1), room(2), room(3)] })
    editor.select([3, 1, 2])
    map.data = mapData({ rooms: [room(2, {}, { hidden: true }), room(3)] })
    await nextTick()
    expect(editor.selected).toEqual([3])
    useSettingsStore().showHiddenRooms = true
    editor.select([2])
    await nextTick()
    expect(editor.selected).toEqual([2])
  })

  it('reinigt in der Reihenfolge des Antippens mit den Raumwerten', async () => {
    const sent = serve(() => ({ ok: true }))
    const ui = useUiStore()
    const map = useMapStore()
    const editor = useEditorStore()
    useRobotStore().state = robotState({ customized_cleaning: true, cleangenius: 'off' })
    map.data = mapData({ rooms: [room(1, { cleanset: [3, 16, 2, 1, 1], wetness: 20 }), room(2)] })
    editor.toggle(2)
    editor.toggle(1)
    const cleaning = useRoomActions().clean('Bad')
    ui.answer('')
    await cleaning
    expect(sent[0]?.body).toEqual({
      action: 'clean',
      map_id: 24,
      ids: [2, 1],
      times: { 1: 2 },
      params: { 1: { suction: 3, wetness: 20 }, 2: { suction: null, wetness: null } },
    })
  })
})

describe('Zonen', () => {
  const rect = [0, 0, 1000, 1000]

  it('übernimmt sie vom Roboter und verliert lokale Änderungen nicht', async () => {
    const map = useMapStore()
    const editor = useEditorStore()
    map.data = mapData({ zones: { rect: [rect] } })
    await nextTick()
    expect(editor.zones.nogo).toEqual([rect])
    editor.toggleEditing({ kind: 'nogo', index: 0 })
    editor.dragHandle('end', [40, 59])
    expect(editor.zones.nogo).toEqual([[0, 0, 2000, 2000]])
    map.data = mapData({ zones: { rect: [] } })
    await nextTick()
    expect(editor.zones.nogo).toHaveLength(1)
  })

  it('sendet beim Speichern alle Arten samt unbekannter Einträge', async () => {
    const sent = serve(() => ({ ok: true }))
    const map = useMapStore()
    const editor = useEditorStore()
    map.data = mapData({ zones: { rect: [rect], line: [[1, 2, 3, 4]], nocpt: [[9]] } })
    await nextTick()
    editor.deleteZone({ kind: 'nogo', index: 0 })
    expect(editor.dirty).toBe(true)
    await editor.saveZones()
    expect(sent[0]?.body).toEqual({
      action: 'zones', map_id: 24, walls: [[1, 2, 3, 4]], zones: [], no_mops: [], extras: { nocpt: [[9]], addcpt: [] },
    })
    expect(editor.dirty).toBe(false)
  })

  it('schickt Reinigungszonen nie als gespeicherte Zonen', () => {
    const editor = useEditorStore()
    editor.zones.clean.push([0, 0, 1, 1])
    expect(editor.dirty).toBe(false)
  })
})
