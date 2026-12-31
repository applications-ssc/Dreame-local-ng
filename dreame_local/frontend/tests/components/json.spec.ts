import { mount } from '@vue/test-utils'
import { beforeEach, expect, it } from 'vitest'
import { nextTick } from 'vue'
import JsonViewer from '@/components/json/JsonViewer.vue'
import { i18n } from '@/i18n'
import { useSettingsStore } from '@/stores/settings'

beforeEach(() => (i18n.global.locale.value = 'de'))
const value = { did: 'A', params: { siid: 4, in: [1, 2] }, leer: {} }
const show = () => mount(JsonViewer, { props: { value }, global: { plugins: [i18n] } })

it('zeigt JSON formatiert mit eingeklappten Unterobjekten', async () => {
  const viewer = show()
  expect(viewer.text()).toContain('did: "A"')
  expect(viewer.text()).toContain('2 Einträge')
  expect(viewer.text()).not.toContain('siid')
  await viewer.get('[aria-label="params aufklappen"]').trigger('click')
  expect(viewer.text()).toContain('siid: 4')
  await viewer.get('[aria-label="params einklappen"]').trigger('click')
  expect(viewer.text()).not.toContain('siid')
  // Leere Objekte haben nichts zum Aufklappen.
  expect(viewer.find('[aria-label^="leer"]').exists()).toBe(false)
})

it('zeigt JSON wahlweise unformatiert, für alle Anzeigen gleich', async () => {
  const viewers = [show(), show()]
  useSettingsStore().rawJson = true
  await nextTick()
  for (const viewer of viewers) expect(viewer.get('pre').text()).toBe(JSON.stringify(value))
})
