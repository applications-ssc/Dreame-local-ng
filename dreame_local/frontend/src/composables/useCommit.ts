import { computed, shallowRef } from 'vue'

/**
 * Eingabefeld, dessen Wert erst der Roboter bestätigt: Bis dahin zeigt es die Wahl und ist gesperrt,
 * danach wieder den Wert aus dem Store. So springt ein abgelehnter Wert von selbst zurück.
 */
export function useCommit<T>(current: () => T, commit: () => ((value: T) => unknown) | undefined) {
  const draft = shallowRef<{ value: T } | null>(null)
  const shown = computed(() => (draft.value ? draft.value.value : current()))
  const saving = shallowRef(false)

  /** Anzeige ohne Senden, z. B. während ein Schieber gezogen wird */
  function preview(value: T) {
    draft.value = { value }
  }
  async function save(value: T) {
    draft.value = { value }
    saving.value = true
    try {
      await commit()?.(value)
    } finally {
      draft.value = null
      saving.value = false
    }
  }
  return { shown, saving, preview, save }
}
