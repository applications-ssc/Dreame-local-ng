import { useDocumentVisibility } from '@vueuse/core'
import { onBeforeUnmount, onMounted, toValue, watch, type MaybeRefOrGetter } from 'vue'

/**
 * Ruft `task` zyklisch auf, solange die Komponente besteht. Pausiert im Hintergrund-Tab und holt beim
 * Zurückkehren sofort nach; ein kürzerer Abstand gilt ab dem Moment, in dem er sich ändert.
 */
export function usePolling(task: () => Promise<unknown>, interval: MaybeRefOrGetter<number>, { immediate = true } = {}) {
  const visibility = useDocumentVisibility()
  let timer: ReturnType<typeof setTimeout> | undefined
  let running = false
  let active = false

  function schedule() {
    clearTimeout(timer)
    if (active) timer = setTimeout(run, toValue(interval))
  }
  async function run() {
    clearTimeout(timer)
    if (visibility.value === 'visible' && !running) {
      running = true
      try {
        await task()
      } finally {
        running = false
      }
    }
    schedule()
  }

  onMounted(() => {
    active = true
    if (immediate) void run()
    else schedule()
  })
  onBeforeUnmount(() => {
    active = false
    clearTimeout(timer)
  })
  watch(visibility, (value) => {
    if (active && value === 'visible') void run()
  })
  watch(() => toValue(interval), () => {
    if (!running) schedule()
  })
}
