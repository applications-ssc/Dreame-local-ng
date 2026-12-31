import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError, checkMap, getDiagnostics } from '@/api'
import type { Diagnostics, MapCheck } from '@/api/types'
import { reasonOf } from '@/i18n/reason'
import { groupEvents } from '@/lib/events'
import { msg, type Text } from '@/lib/text'
import { useSettingsStore } from './settings'

const MAX_UPLOADS = 25

export const useDiagnosticsStore = defineStore('diagnostics', () => {
  const settings = useSettingsStore()
  const data = shallowRef<Diagnostics | null>(null)
  const failed = ref(false)

  async function load() {
    try {
      const answer = await getDiagnostics()
      // Unverändertes behalten: Die Ereignisliste ist lang.
      if (JSON.stringify(answer) !== JSON.stringify(data.value)) data.value = answer
      failed.value = false
    } catch {
      failed.value = true
    }
  }

  const clients = computed(() => data.value?.clients ?? [])
  const events = computed(() => data.value?.events ?? [])
  const eventGroups = computed(() => groupEvents(events.value.slice(0, settings.eventLimit)))
  const uploads = computed(() => (data.value?.uploads ?? []).slice(0, MAX_UPLOADS))

  // ---- Kartenprüfung
  const mapCheck = shallowRef<{ message: Text; result?: MapCheck } | null>(null)
  async function runMapCheck() {
    mapCheck.value = { message: msg('diagnostics.checking') }
    try {
      const result = await checkMap()
      const message = result.ok
        ? msg('diagnostics.mapValid')
        : msg('diagnostics.mapInvalid', { reason: reasonOf(ApiError.from(result)) })
      mapCheck.value = { message, result }
    } catch (error) {
      mapCheck.value = { message: msg('diagnostics.mapCheckFailed', { reason: reasonOf(error) }) }
    }
  }

  return { data, failed, load, clients, events, eventGroups, uploads, mapCheck, runMapCheck }
})
