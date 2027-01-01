import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError, getShortcuts, sendShortcutAction } from '@/api'
import type { Shortcut, ShortcutAction, ShortcutOverview, ShortcutRoom } from '@/api/types'
import { reasonOf } from '@/i18n/reason'
import { msg, type Text } from '@/lib/text'
import { mapLabel, roomLabel } from './map'
import { useUiStore } from './ui'

export const MAX_NAME = 20
const COPY_SUFFIX = ' (DUP)'

export interface DraftRoom extends ShortcutRoom {
  included: boolean
}
/** Raumliste in Bearbeitung; `id` null: neu */
export interface Draft {
  id: number | null
  name: string
  /** Karte, deren Räume zur Wahl stehen; null: unbekannt */
  mapId: number | null
  hasExtra: boolean
  rooms: DraftRoom[]
}

/** Raumlisten (Kurzbefehle) auf dem Roboter und der Entwurf im Editor. */
export const useShortcutsStore = defineStore('shortcuts', () => {
  const ui = useUiStore()
  const overview = shallowRef<ShortcutOverview | null>(null)
  const loading = ref(false)
  const loadError = shallowRef<Text | null>(null)
  const draft = ref<Draft | null>(null)

  const items = computed(() => overview.value?.items ?? [])
  const mapIds = computed(() => overview.value?.maps?.ids ?? [])
  const mapItems = computed(() => overview.value?.maps?.items ?? [])
  const currentMap = computed(() => overview.value?.maps?.current ?? null)
  const hasSeveralMaps = computed(() => mapIds.value.length > 1)
  /**
   * Karte einer Raumliste; null, wenn sie keine nennt. Nennt sie eine nicht gespeicherte Karte, zählt das nur
   * bei mehreren Karten: Dort wären die Namen einer anderen Karte falsch.
   */
  function mapOf({ map_id: id }: Pick<Shortcut, 'map_id'>) {
    return id && id > 0 && (hasSeveralMaps.value || mapIds.value.includes(id)) ? id : null
  }
  const mapNameOf = (id: number) => mapLabel(mapItems.value, id)
  /** Räume der Karte; ohne Karte die der aktiven */
  const roomsOf = (mapId: number | null) =>
    (mapId === null ? overview.value?.rooms : overview.value?.rooms_by_map?.[mapId]) ?? []
  const options = computed(() => overview.value?.options ?? { suction: [], water: [], modes: [] })
  const roomOf = (id: number, mapId: number | null) => roomsOf(mapId).find((room) => room.id === id)
  const nameOf = (id: number, mapId: number | null): Text => roomLabel(roomOf(id, mapId) ?? { id, name: '', named: false })
  const status = computed<Text | null>(() => {
    if (loading.value) return msg('shortcuts.loading')
    if (loadError.value) return msg('shortcuts.unreachable', { reason: loadError.value })
    if (!overview.value || overview.value.ok) return null
    const reason = reasonOf(ApiError.from(overview.value))
    return msg(overview.value.cached ? 'shortcuts.robotUnreachableCached' : 'shortcuts.robotUnreachable', { reason })
  })

  async function load() {
    loading.value = true
    try {
      overview.value = await getShortcuts()
      loadError.value = null
    } catch (error) {
      loadError.value = reasonOf(error)
    } finally {
      loading.value = false
    }
  }

  async function run(action: ShortcutAction, label: Text) {
    try {
      await sendShortcutAction(action)
      ui.notify(msg('common.done', { label }))
      return true
    } catch (error) {
      ui.notify(msg('common.failed', { label }), { detail: reasonOf(error), kind: 'err' })
      return false
    }
  }
  async function change(action: ShortcutAction, label: Text) {
    const done = await run(action, label)
    if (done) await load()
    return done
  }

  const start = (id: number) => run({ action: 'start', id }, msg('shortcuts.start'))
  const rename = (id: number, name: string) => change({ action: 'rename', id, name }, msg('common.rename'))
  const remove = (id: number) => change({ action: 'delete', id }, msg('common.delete'))
  const onMap = (mapId: number | null) => (mapId === null ? {} : { map_id: mapId })
  function duplicate(shortcut: Shortcut) {
    const { name, rooms } = shortcut
    const copy = name.slice(0, MAX_NAME - COPY_SUFFIX.length) + COPY_SUFFIX
    return change({ action: 'save', id: null, name: copy, rooms, ...onMap(mapOf(shortcut)) }, msg('shortcuts.duplicate'))
  }

  /** Karte für neue Raumlisten: die des Roboters, sonst die erste gespeicherte */
  const defaultMap = () => mapIds.value.find((id) => id === currentMap.value) ?? mapIds.value[0] ?? null
  function edit(shortcut: Shortcut | null) {
    draft.value = {
      id: shortcut?.id ?? null,
      name: shortcut?.name ?? '',
      hasExtra: Boolean(shortcut?.extra),
      ...draftRooms(shortcut ? mapOf(shortcut) : defaultMap(), shortcut?.rooms),
    }
  }
  /** Andere Karte für eine neue Raumliste: Die bisherige Auswahl gilt dort nicht. */
  function setDraftMap(mapId: number) {
    if (draft.value?.id === null && mapId !== draft.value.mapId) Object.assign(draft.value, draftRooms(mapId))
  }
  function draftRooms(mapId: number | null, chosen: ShortcutRoom[] = []): Pick<Draft, 'mapId' | 'rooms'> {
    const isChosen = (id: number) => chosen.some((room) => room.id === id)
    // Ausgeblendete Räume erscheinen nur, wenn sie schon in der Liste stehen.
    const others = roomsOf(mapId).filter((room) => !room.hidden && !isChosen(room.id))
    const withDefaults = (room: Partial<ShortcutRoom> & { id: number }, included: boolean): DraftRoom => ({
      ...room,
      suction: room.suction ?? 'standard',
      water: room.water ?? 'medium',
      times: room.times ?? 1,
      mode: room.mode ?? options.value.modes[0] ?? null,
      included,
    })
    return {
      mapId,
      rooms: [...chosen.map((room) => withDefaults(room, true)), ...others.map(({ id }) => withDefaults({ id }, false))],
    }
  }
  const cancelEdit = () => (draft.value = null)
  function reorderDraft(ids: number[]) {
    const current = draft.value
    if (current) current.rooms = ids.flatMap((id) => current.rooms.find((room) => room.id === id) ?? [])
  }
  async function saveDraft() {
    if (!draft.value) return
    const { id, mapId, rooms } = draft.value
    const name = draft.value.name.trim()
    const chosen = rooms.filter((room) => room.included).map(({ included: _included, ...room }) => room)
    if (!name) ui.notify(msg('toast.nameMissing'), { kind: 'warn' })
    else if (!chosen.length) ui.notify(msg('toast.noRooms'), { kind: 'warn' })
    else if (await run({ action: 'save', id, name, rooms: chosen, ...(id === null && onMap(mapId)) }, msg('common.save'))) {
      draft.value = null
      await load()
    }
  }

  return {
    overview, loading, loadError, status, items, options, roomOf, nameOf, load,
    mapIds, currentMap, hasSeveralMaps, mapOf, mapNameOf,
    start, rename, remove, duplicate,
    draft, edit, setDraftMap, cancelEdit, reorderDraft, saveDraft,
  }
})
