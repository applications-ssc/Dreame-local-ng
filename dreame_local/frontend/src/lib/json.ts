import type { JsonValue } from '@/api/types'

const MAX_DEPTH = 8

/** Zeichenketten, die ein JSON-Objekt oder -Array enthalten, für die Anzeige auflösen. */
export function expandJson(value: JsonValue, depth = 0): JsonValue {
  if (depth > MAX_DEPTH) return value
  if (typeof value === 'string') {
    const text = value.trim()
    if (!/^(\{[^]*\}|\[[^]*\])$/.test(text)) return value
    try {
      return expandJson(JSON.parse(text), depth + 1)
    } catch {
      return value
    }
  }
  if (Array.isArray(value)) return value.map((entry) => expandJson(entry, depth + 1))
  if (isObject(value)) {
    return Object.fromEntries(Object.entries(value).map(([key, entry]) => [key, expandJson(entry, depth + 1)]))
  }
  return value
}

export const isObject = (value: JsonValue): value is { [key: string]: JsonValue } =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export const isContainer = (value: JsonValue) => typeof value === 'object' && value !== null
