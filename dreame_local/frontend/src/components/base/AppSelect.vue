<script setup lang="ts" generic="T extends string | number">
import { computed } from 'vue'
import { useCommit } from '@/composables/useCommit'

export interface SelectOption<V> {
  value: V
  label: string
}

const props = defineProps<{
  modelValue: T | null | undefined
  options: SelectOption<T>[]
  disabled?: boolean
  /** Text, wenn kein Wert der Liste gewählt ist */
  placeholder?: string
  /** Asynchrone Übernahme statt `update:modelValue`; das Feld bleibt bis zum Ergebnis gesperrt. */
  commit?: (value: T) => unknown
}>()
const emit = defineEmits<{ 'update:modelValue': [value: T] }>()

const { shown, saving, save } = useCommit<T | null | undefined>(
  () => props.modelValue,
  () => (value) => (props.commit ? props.commit(value as T) : emit('update:modelValue', value as T)),
)
const index = computed(() => props.options.findIndex((option) => option.value === shown.value))

function choose(event: Event) {
  const option = props.options[Number((event.target as HTMLSelectElement).value)]
  if (option) void save(option.value)
}
</script>

<template>
  <select class="select" :value="index" :disabled="disabled || saving" @change="choose">
    <option v-if="index < 0" :value="-1" disabled hidden>{{ placeholder ?? '–' }}</option>
    <option v-for="(option, position) in options" :key="option.value" :value="position">{{ option.label }}</option>
  </select>
</template>

<style scoped>
.select {
  width: 100%;
  min-height: var(--field-h);
  padding: 0.45rem 0.75rem;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
}
.select:disabled {
  opacity: 0.6;
}
</style>
