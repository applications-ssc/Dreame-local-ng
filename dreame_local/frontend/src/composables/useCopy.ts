import { useClipboard } from '@vueuse/core'
import { msg } from '@/lib/text'
import { useUiStore } from '@/stores/ui'

/** Text in die Zwischenablage legen, auch ohne HTTPS, und das Ergebnis melden. */
export function useCopy() {
  const ui = useUiStore()
  const { copy: write } = useClipboard({ legacy: true })
  return async function copy(text: string) {
    try {
      await write(text)
      ui.notify(msg('common.copied'))
    } catch {
      ui.notify(msg('common.copyFailed'), { kind: 'err' })
    }
  }
}
