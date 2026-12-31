<script setup lang="ts" generic="T extends string">
import { nextTick, useId, useTemplateRef } from 'vue'
import AppIcon from './AppIcon.vue'

export interface Tab<V> {
  id: V
  label: string
  icon?: string
}

const props = defineProps<{ tabs: Tab<T>[]; label: string }>()
const active = defineModel<T>({ required: true })
defineSlots<Record<T, () => unknown>>()

const uid = useId()
const buttons = useTemplateRef<HTMLButtonElement[]>('buttons')

/** Pfeiltasten, Pos1 und Ende wie im ARIA-Muster „Tabs“ */
async function onKeydown(event: KeyboardEvent) {
  const count = props.tabs.length
  const index = props.tabs.findIndex((tab) => tab.id === active.value)
  const target = { ArrowRight: (index + 1) % count, ArrowLeft: (index - 1 + count) % count, Home: 0, End: count - 1 }[
    event.key
  ]
  const tab = target === undefined ? undefined : props.tabs[target]
  if (!tab) return
  event.preventDefault()
  active.value = tab.id
  await nextTick()
  buttons.value?.find((button) => button.getAttribute('aria-selected') === 'true')?.focus()
}
</script>

<template>
  <div class="tabs" role="tablist" :aria-label="label" @keydown="onKeydown">
    <button
      v-for="tab in tabs"
      :id="`${uid}-${tab.id}`"
      :key="tab.id"
      ref="buttons"
      type="button"
      role="tab"
      :aria-controls="`${uid}-${tab.id}-panel`"
      :aria-selected="tab.id === active"
      :tabindex="tab.id === active ? 0 : -1"
      @click="active = tab.id"
    >
      <AppIcon v-if="tab.icon" :name="tab.icon" />{{ tab.label }}
    </button>
  </div>
  <section
    v-for="tab in tabs"
    v-show="tab.id === active"
    :id="`${uid}-${tab.id}-panel`"
    :key="tab.id"
    class="panel"
    role="tabpanel"
    :aria-labelledby="`${uid}-${tab.id}`"
  >
    <slot :name="tab.id" />
  </section>
</template>

<style scoped>
.tabs {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  gap: 0.25rem;
  padding: 0.25rem;
  border-radius: 999px;
  background: var(--surface-2);
}
button {
  flex: 1 1 auto;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  min-height: 2.5rem;
  padding: 0.35rem 0.6rem;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font: inherit;
  font-weight: 650;
  font-size: 0.9375rem;
  cursor: pointer;
  transition:
    background-color 0.15s,
    color 0.15s;
}
button:hover {
  color: var(--ink);
}
button[aria-selected='true'] {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow);
}
.panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.9rem;
  align-content: start;
}
@media (pointer: coarse) {
  button {
    min-height: 2.75rem;
  }
}
@media (max-width: 30rem) {
  button {
    padding-inline: 0.3rem;
    gap: 0.3rem;
    font-size: 0.8125rem;
  }
}
</style>
