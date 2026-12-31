<script setup lang="ts">
import { useCommit } from '@/composables/useCommit'

const props = defineProps<{
  modelValue: boolean
  label: string
  disabled?: boolean
  /** Asynchrone Übernahme statt `update:modelValue` */
  commit?: (value: boolean) => unknown
}>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const { shown, saving, save } = useCommit(
  () => props.modelValue,
  () => props.commit ?? ((value) => emit('update:modelValue', value)),
)
</script>

<template>
  <label class="switch">
    <input
      type="checkbox"
      role="switch"
      :checked="shown"
      :disabled="disabled || saving"
      @change="save(($event.target as HTMLInputElement).checked)"
    />
    <span>{{ label }}</span>
  </label>
</template>

<style scoped>
.switch {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  min-height: 2.5rem;
  cursor: pointer;
  font-weight: 600;
  font-size: 0.9375rem;
}
.switch input {
  appearance: none;
  flex: none;
  width: 2.5rem;
  height: 1.5rem;
  margin: 0;
  border: 1px solid var(--line-strong);
  border-radius: 99px;
  background: var(--surface-2);
  position: relative;
  cursor: pointer;
  transition: background-color 0.15s;
}
.switch input::after {
  content: '';
  position: absolute;
  left: 0.15rem;
  top: 0.15rem;
  width: 1rem;
  height: 1rem;
  border-radius: 50%;
  background: var(--ink);
  transition: transform 0.15s;
}
.switch input:checked {
  background: var(--accent);
  border-color: var(--accent);
}
.switch input:checked::after {
  transform: translateX(1rem);
  background: var(--on-accent);
}
.switch:has(input:disabled) {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
