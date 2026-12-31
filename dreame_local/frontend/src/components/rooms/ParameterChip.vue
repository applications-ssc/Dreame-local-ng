<script setup lang="ts" generic="T extends string | number">
import AppIcon from '@/components/base/AppIcon.vue'
import AppSelect, { type SelectOption } from '@/components/base/AppSelect.vue'

/** Kompakter Wert eines Raums zum Ändern; der Slot ersetzt die Auswahl durch ein anderes Eingabefeld. */
defineProps<{
  label: string
  hint?: string
  icons?: string[]
  modelValue?: T | null
  options?: SelectOption<T>[]
  placeholder?: string
  disabled?: boolean
  /** Wert gilt gerade nicht */
  inactive?: boolean
  /** Bedeutung am Roboter nicht belegt */
  unverified?: boolean
  commit?: (value: T) => unknown
}>()
defineEmits<{ 'update:modelValue': [value: T] }>()
</script>

<template>
  <span class="chip" :class="{ inactive, unverified }" :title="hint">
    <AppIcon v-for="icon in icons" :key="icon" :name="icon" class="icon" />
    <slot>
      <AppSelect
        class="select"
        :model-value="modelValue"
        :options="options ?? []"
        :placeholder="placeholder"
        :disabled="disabled || inactive"
        :aria-label="label"
        :commit="commit"
        @update:model-value="$emit('update:modelValue', $event)"
      />
    </slot>
  </span>
</template>

<style scoped>
.chip {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  max-width: 100%;
  padding: 0.12rem 0.5rem;
  border-radius: 999px;
  background: var(--surface-2);
  box-shadow: inset 0 0 0 1px var(--line-strong);
  font-size: 0.8125rem;
}
.unverified {
  background: transparent;
  color: var(--muted);
}
.inactive {
  opacity: 0.45;
}
.icon {
  width: 1rem;
  height: 1rem;
}
.select {
  width: auto;
  min-width: 0;
  min-height: 0;
  padding: 0.12rem 0.2rem;
  border: 0;
  background: transparent;
  color: inherit;
  font-weight: 650;
  line-height: 1.3;
  cursor: pointer;
}
.select :deep(option) {
  background: var(--surface);
  color: var(--ink);
}
@media (pointer: coarse) {
  .select {
    min-height: 2rem;
  }
}
</style>
