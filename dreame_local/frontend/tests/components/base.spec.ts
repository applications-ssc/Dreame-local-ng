import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import AppSelect from '@/components/base/AppSelect.vue'
import SortableList from '@/components/base/SortableList.vue'
import { i18n } from '@/i18n'

it('Auswahl sperrt bis zur Antwort und springt bei Ablehnung zurück', async () => {
  let answer = () => {}
  const chosen: number[] = []
  const select = mount(AppSelect<number>, {
    props: {
      modelValue: 1,
      options: [{ value: 1, label: 'Eins' }, { value: 2, label: 'Zwei' }],
      commit: (value: number) => {
        chosen.push(value)
        return new Promise<void>((resolve) => (answer = resolve))
      },
    },
  })
  const element = select.element as HTMLSelectElement
  await select.get('select').setValue('1')
  expect([chosen, element.disabled, element.selectedOptions[0]?.text]).toEqual([[2], true, 'Zwei'])
  answer()
  await flushPromises()
  expect([element.disabled, element.selectedOptions[0]?.text]).toEqual([false, 'Eins'])
})

it('Liste meldet die neue Folge und lässt unbewegliche Einträge aus', async () => {
  const items = [{ id: 1 }, { id: 2 }, { id: 3 }]
  const list = mount(SortableList<{ id: number }>, {
    props: { items, nameOf: ({ id }: { id: number }) => `R${id}`, canMove: ({ id }: { id: number }) => id !== 3 },
    slots: { default: () => 'x' },
    global: { plugins: [i18n] },
  })
  const buttons = list.findAll('button')
  expect(buttons).toHaveLength(4)
  await buttons[1]!.trigger('click') // R1 nach unten
  await buttons[0]!.trigger('click') // R1 nach oben: schon oben
  expect(list.emitted('reorder')).toEqual([[[2, 1], 1]])
})
