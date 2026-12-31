import { useI18n } from 'vue-i18n'
import { FALLBACK_LOCALE } from '@/i18n'
import { dynamicKey, type Text } from '@/lib/text'

/** Löst `Text` und Werte des Roboters in der aktuellen Sprache auf. */
export function useText() {
  const { t, te } = useI18n()

  function text(value: Text): string {
    if (typeof value === 'string') return value
    const params = Object.fromEntries(
      Object.entries(value.params ?? {}).map(([name, param]) => [name, typeof param === 'number' ? param : text(param)]),
    )
    return value.count === undefined ? t(value.key, params) : t(value.key, { ...params, n: value.count }, value.count)
  }

  /** Bezeichnung zu einem Wert des Roboters; für unbekannte Werte gilt `fallback`. */
  function label(group: string, value: string | number | null | undefined, fallback = String(value)): string {
    if (value === null || value === undefined || value === '') return '–'
    const key = dynamicKey(group, value)
    return te(key) || te(key, FALLBACK_LOCALE) ? t(key) : fallback
  }

  return { t, text, label }
}
