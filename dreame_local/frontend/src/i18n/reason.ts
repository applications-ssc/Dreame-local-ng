import { ApiError } from '@/api'
import { dynamicKey, msg, type Text } from '@/lib/text'
import { isKnownError } from '.'

/** Grund eines Fehlers: übersetzbar, wenn der Code bekannt ist, sonst die Meldung selbst. */
export function reasonOf(error: unknown): Text {
  if (error instanceof ApiError && isKnownError(error.code)) {
    return msg(dynamicKey('error', error.code), error.params)
  }
  return error instanceof Error ? error.message : String(error)
}
