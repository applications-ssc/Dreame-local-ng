import { describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { useRoomActions } from '@/composables/useRoomActions'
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
      action: 'zones', walls: [[1, 2, 3, 4]], zones: [], no_mops: [], extras: { nocpt: [[9]], addcpt: [] },
    })
    expect(editor.dirty).toBe(false)
  })

  it('schickt Reinigungszonen nie als gespeicherte Zonen', () => {
    const editor = useEditorStore()
    editor.zones.clean.push([0, 0, 1, 1])
    expect(editor.dirty).toBe(false)
  })
})
