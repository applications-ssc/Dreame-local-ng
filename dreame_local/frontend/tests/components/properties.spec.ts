import { mount } from '@vue/test-utils'
import { beforeEach, expect, it } from 'vitest'
import PropertyTable from '@/components/diagnostics/PropertyTable.vue'
import { i18n } from '@/i18n'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'
import { robotState } from '../helpers'

beforeEach(() => {
  i18n.global.locale.value = 'de'
  useSettingsStore().locale = 'de'
  useRobotStore().state = robotState({ props: { VOLUME: 50, SUCTION_LEVEL: 1, AUTO_EMPTY_STATUS: 0, ZZZ_10: 1, ZZZ_9: 1 } })
})
const show = () => mount(PropertyTable, { global: { plugins: [i18n] } })
const names = (table: ReturnType<typeof show>) => table.findAll('tbody th').map((cell) => cell.text())

it('sortiert per Klick auf den Spaltenkopf aufsteigend, absteigend und wieder gar nicht', async () => {
  const table = show()
  const server = ['Lautstärke', 'Saugstärke', 'Absaugstation-Status', 'Zzz 10', 'Zzz 9']
  const sorted = ['Absaugstation-Status', 'Lautstärke', 'Saugstärke', 'Zzz 9', 'Zzz 10']
  const state = () => [table.get('thead th').attributes('aria-sort'), names(table)]
  expect(state()).toEqual(['none', server])
  await table.get('thead button').trigger('click')
  expect(state()).toEqual(['ascending', sorted])
  await table.get('thead button').trigger('click')
  expect(state()).toEqual(['descending', [...sorted].reverse()])
  await table.get('thead button').trigger('click')
  expect(state()).toEqual(['none', server])
})

it('filtert nach Bezeichnung und technischem Namen', async () => {
  const table = show()
  const filter = table.get('input[type="search"]')
  await filter.setValue(' STÄRKE ')
  expect(names(table)).toEqual(['Lautstärke', 'Saugstärke'])
  await filter.setValue('suction_')
  expect(names(table)).toEqual(['Saugstärke'])
  await filter.setValue('gibt es nicht')
  expect(table.text()).toContain('Keine Eigenschaft passt zum Filter.')
  await filter.setValue('')
  expect(names(table)).toHaveLength(5)
})
