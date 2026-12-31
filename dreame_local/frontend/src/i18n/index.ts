import { createI18n } from 'vue-i18n'
import de from '@/locales/de.json'
import en from '@/locales/en.json'

/** Weitere Sprache: Datei unter `locales/` anlegen und hier eintragen. */
export const LOCALES = { de: 'Deutsch', en: 'English' }
export type Locale = keyof typeof LOCALES
export const FALLBACK_LOCALE: Locale = 'en'
const messages: Record<Locale, typeof de> = { de, en }

type Leaves<T> = { [K in keyof T & string]: T[K] extends string ? K : `${K}.${Leaves<T[K]>}` }[keyof T & string]
export type MessageKey = Leaves<typeof de>

export const isLocale = (value: unknown): value is Locale => typeof value === 'string' && value in LOCALES

/** Erste unterstützte Sprache des Browsers, z. B. `de-AT` → `de`. */
export function preferredLocale(languages: readonly string[]): Locale {
  return languages.map((tag) => tag.toLowerCase().split('-')[0]).find(isLocale) ?? FALLBACK_LOCALE
}

const dateTime = { dateStyle: 'short', timeStyle: 'medium' } as const

export const i18n = createI18n({
  legacy: false,
  locale: FALLBACK_LOCALE as Locale,
  fallbackLocale: FALLBACK_LOCALE,
  messages,
  datetimeFormats: { de: { dateTime }, en: { dateTime } },
})

export const isKnownError = (code: string) => code in de.error
