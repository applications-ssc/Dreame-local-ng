import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import type { Text } from '@/lib/text'

export type ToastKind = 'ok' | 'info' | 'warn' | 'err'
export interface Toast {
  id: number
  kind: ToastKind
  title: Text
  detail?: Text
}
export interface DialogOptions {
  title: Text
  body?: Text[]
  confirm: Text
  danger?: boolean
  input?: { label: Text; value: string }
}

const MAX_TOASTS = 3
/** Fehler bleiben stehen, bis man sie schließt. */
const TOAST_MS: Partial<Record<ToastKind, number>> = { ok: 4500, info: 4500, warn: 8000 }

/** Meldungen und der eine Dialog der Oberfläche. */
export const useUiStore = defineStore('ui', () => {
  const toasts = ref<Toast[]>([])
  let nextId = 1

  function dismiss(id: number) {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }
  function notify(title: Text, { detail, kind = 'ok' }: { detail?: Text; kind?: ToastKind } = {}) {
    const id = nextId++
    toasts.value = [...toasts.value, { id, kind, title, detail }].slice(-MAX_TOASTS)
    const duration = TOAST_MS[kind]
    if (duration) setTimeout(() => dismiss(id), duration)
  }

  const dialog = shallowRef<DialogOptions | null>(null)
  let settle: ((answer: string | null) => void) | null = null

  function open(options: DialogOptions) {
    settle?.(null)
    dialog.value = options
    return new Promise<string | null>((resolve) => (settle = resolve))
  }
  /** `null` heißt abgebrochen. */
  function answer(value: string | null) {
    dialog.value = null
    settle?.(value)
    settle = null
  }
  const confirm = async (options: Omit<DialogOptions, 'input'>) => (await open(options)) !== null
  /** Eingegebener Text; leer oder abgebrochen ergibt `null`. */
  const prompt = async (options: DialogOptions & Required<Pick<DialogOptions, 'input'>>) =>
    (await open(options))?.trim() || null

  return { toasts, notify, dismiss, dialog, answer, confirm, prompt }
})
