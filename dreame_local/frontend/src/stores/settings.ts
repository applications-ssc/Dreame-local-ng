import { useLocalStorage, usePreferredDark, usePreferredLanguages } from '@vueuse/core'
import { defineStore } from 'pinia'
import { computed } from 'vue'
import { isLocale, preferredLocale, type Locale } from '@/i18n'
import { SORT_DEFAULTS, SORT_KEYS, type SortDirection, type SortKey } from '@/lib/rooms'
import { useRobotStore } from './robot'

export const MARKER_LAYERS = ['charger', 'carpet', 'furn', 'obs', 'pt', 'dir'] as const
export type MarkerLayer = (typeof MARKER_LAYERS)[number]
export const EVENT_LIMITS = [25, 50, 100, 250]
/** Folge beim Klick auf den Spaltenkopf; `none`: Reihenfolge des Servers */
export const PROPERTY_SORTS = ['none', 'asc', 'desc'] as const
export type PropertySort = (typeof PROPERTY_SORTS)[number]

/** Einstellungen dieses Browsers, bleiben im localStorage erhalten. */
export const useSettingsStore = defineStore('settings', () => {
  // ---- Sprache: bis zur ersten Wahl gilt die Sprache des Browsers
  const languages = usePreferredLanguages()
  const chosenLocale = useLocalStorage<string>('dl-locale', '')
  const locale = computed<Locale>({
    get: () => (isLocale(chosenLocale.value) ? chosenLocale.value : preferredLocale(languages.value)),
    set: (value) => (chosenLocale.value = value),
  })

  // ---- Darstellung: bis zur ersten Wahl gilt das Betriebssystem
  const prefersDark = usePreferredDark()
  const chosenTheme = useLocalStorage<string>('dl-theme', '')
  const theme = computed(() =>
    chosenTheme.value === 'dark' || chosenTheme.value === 'light' ? chosenTheme.value : prefersDark.value ? 'dark' : 'light',
  )
  const toggleTheme = () => (chosenTheme.value = theme.value === 'dark' ? 'light' : 'dark')

  const rawJson = useLocalStorage('dl-json-raw', false)

  // ---- Karte und Räume
  const mapView = useLocalStorage<'auto' | 'live' | 'saved'>('mapView', 'auto')
  // Karten-IDs gelten nur für einen Roboter.
  const robot = useRobotStore()
  const mapIds = useLocalStorage<Record<string, number>>('dl-map-ids', {})
  /** Angezeigte gespeicherte Karte; null: die Karte des Roboters */
  const mapId = computed<number | null>({
    get: () => mapIds.value[robot.robotId] ?? null,
    set: (value) => {
      const { [robot.robotId]: _previous, ...others } = mapIds.value
      mapIds.value = value === null ? others : { ...others, [robot.robotId]: value }
    },
  })
  const showHiddenRooms = useLocalStorage('dl-show-hidden-rooms', false)
  const hiddenMarkers = useLocalStorage<MarkerLayer[]>('dl-mk-off', [])
  function toggleMarker(layer: MarkerLayer) {
    hiddenMarkers.value = hiddenMarkers.value.includes(layer)
      ? hiddenMarkers.value.filter((entry) => entry !== layer)
      : [...hiddenMarkers.value, layer]
  }

  const storedSort = useLocalStorage<string>('roomSort', 'order')
  const roomSort = computed<SortKey>({
    get: () => SORT_KEYS.find((key) => key === storedSort.value) ?? 'order',
    set: (value) => (storedSort.value = value),
  })
  const sortDirections = useLocalStorage<Partial<Record<SortKey, SortDirection>>>('roomSortDirs', {})
  const sortDirection = computed(() => sortDirections.value[roomSort.value] ?? SORT_DEFAULTS[roomSort.value])
  function toggleSortDirection() {
    sortDirections.value = { ...sortDirections.value, [roomSort.value]: sortDirection.value === 'asc' ? 'desc' : 'asc' }
  }

  // ---- Diagnose
  const eventLimit = useLocalStorage('dl-evcount', EVENT_LIMITS[0]!)
  const autoRefreshEvents = useLocalStorage('dl-events-auto', true)
  const storedPropertySort = useLocalStorage<string>('dl-prop-sort', 'none')
  const propertySort = computed<PropertySort>({
    get: () => PROPERTY_SORTS.find((sort) => sort === storedPropertySort.value) ?? 'none',
    set: (value) => (storedPropertySort.value = value),
  })

  return {
    chosenLocale, locale,
    chosenTheme, theme, toggleTheme,
    rawJson,
    mapView, mapIds, mapId, showHiddenRooms, hiddenMarkers, toggleMarker,
    storedSort, roomSort, sortDirections, sortDirection, toggleSortDirection,
    eventLimit, autoRefreshEvents, storedPropertySort, propertySort,
  }
})
