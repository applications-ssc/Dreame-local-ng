import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, vi } from 'vitest'

// jsdom kennt keine Medienabfragen; die Vorgaben sind hell und ohne Einschränkungen.
vi.stubGlobal('matchMedia', (media: string) => ({
  media,
  matches: false,
  addEventListener: () => {},
  removeEventListener: () => {},
}))

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  setActivePinia(createPinia())
})
