/// <reference types="vite/client" />
import 'vue-router'
import type { MessageKey } from '@/i18n'

declare module 'vue-router' {
  interface RouteMeta {
    title: MessageKey
    icon: string
    /** Abstand der Statusabfrage in ms */
    statePoll: number
  }
}
