import { useLocalStorage, useSessionStorage } from '@vueuse/core'
import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { ApiError, getState, sendCommand, useRobotIdFrom } from '@/api'
import type { Command, RobotState } from '@/api/types'
import { reasonOf } from '@/i18n/reason'
import { mapRequestFrame } from '@/lib/rooms'
import { msg, type Text } from '@/lib/text'
import { useUiStore } from './ui'

/** So lange braucht der Roboter etwa, bis er nach einem Befehl neue Werte meldet. */
const SETTLE_MS = 500

/** Zustand des gewählten Roboters; einzige Stelle, die `api/state` abfragt. */
export const useRobotStore = defineStore('robot', () => {
  const ui = useUiStore()

  // ---- Auswahl: gilt je Tab, die letzte Wahl ist die Vorgabe für neue Tabs
  const robotId = useSessionStorage('dl-robot', '', { flush: 'sync' })
  const lastRobotId = useLocalStorage('dl-robot', '', { flush: 'sync' })
  if (!robotId.value) robotId.value = lastRobotId.value
  useRobotIdFrom(() => robotId.value)

  /** Neu laden statt umschalten: So bleibt sicher kein Zustand des bisherigen Roboters übrig. */
  function select(did: string) {
    robotId.value = did
    lastRobotId.value = did
    window.location.reload()
  }

  // ---- Zustand
  const state = shallowRef<RobotState | null>(null) // letzte gültige Antwort, bleibt bei einem Fehler stehen
  const failed = ref(false)
  /** Auch alle Einzelwerte (`props`) laden; das braucht nur die Diagnose. */
  const withProps = ref(false)
  let started = 0
  let applied = 0

  async function refresh() {
    const turn = ++started
    try {
      const answer = await getState(withProps.value)
      if (turn < applied) return // eine später gestartete Abfrage war schneller
      applied = turn
      state.value = answer
      failed.value = false
      // Ab der ersten Antwort nennt jede Anfrage den angezeigten Roboter.
      if (!robotId.value && answer.did !== 'unknown') robotId.value = answer.did
    } catch (error) {
      if (turn < applied) return
      applied = turn
      failed.value = true
      // Der gewählte Roboter ist weg: nicht still Befehle an einen anderen schicken.
      if (robotId.value && error instanceof ApiError && error.code === 'unknown_robot') select('')
    }
  }

  const connection = computed(() => {
    if (failed.value) return 'lost'
    if (!state.value) return 'connecting'
    return state.value.online ? 'online' : 'offline'
  })
  const isOffline = computed(() => connection.value === 'offline')
  const robots = computed(() => state.value?.robots ?? [])
  const isMoving = computed(() => ['cleaning', 'returning'].includes(state.value?.ha_state ?? ''))
  const cleanGeniusOn = computed(() => Boolean(state.value?.cleangenius) && state.value?.cleangenius !== 'off')
  /** Individuelle Reinigung: Raumwerte statt der globalen Parameter */
  const customizedOn = computed(() => state.value?.customized_cleaning === true && !cleanGeniusOn.value)

  // ---- Befehle
  /** Sendet, meldet das Ergebnis und holt den neuen Stand; true, wenn der Befehl angenommen wurde. */
  async function command(body: Command, label: Text) {
    try {
      await sendCommand(body)
      ui.notify(msg('common.sent', { label }))
    } catch (error) {
      ui.notify(msg('common.failed', { label }), { detail: reasonOf(error), kind: 'err' })
      return false
    }
    await new Promise((resolve) => setTimeout(resolve, SETTLE_MS))
    await refresh()
    return true
  }
  const setCustomized = (value: boolean) =>
    command(
      { set: 'CUSTOMIZED_CLEANING', value },
      msg('common.labelValue', { label: msg('param.customized'), value: msg(value ? 'common.on' : 'common.off') }),
    )
  /** REQUEST_MAP (siid 6, aiid 1) */
  async function requestMap() {
    const label = msg('job.requestMap')
    if (!state.value) await refresh()
    if (!state.value) {
      ui.notify(msg('common.failed', { label }), { detail: msg('connection.lost'), kind: 'err' })
      return false
    }
    const params = { did: String(state.value.did), siid: 6, aiid: 1, in: [{ piid: 2, value: mapRequestFrame() }] }
    return command({ method: 'action', params }, label)
  }

  return {
    robotId, lastRobotId, select,
    state, failed, withProps, refresh, connection, isOffline, robots, isMoving, cleanGeniusOn, customizedOn,
    command, setCustomized, requestMap,
  }
})
