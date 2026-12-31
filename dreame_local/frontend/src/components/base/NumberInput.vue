<script setup lang="ts">
import { useCommit } from '@/composables/useCommit'
import { clamp } from '@/lib/geometry'

/** Ganze Zahl im Bereich `min` bis `max`; `commit` übernimmt sie nach der Eingabe. */
const props = defineProps<{
  modelValue: number | null
  min: number
  max: number
  disabled?: boolean
  commit: (value: number) => unknown
}>()

const { shown, saving, save } = useCommit<number | null>(
  () => props.modelValue,
  () => (value) => props.commit(value as number),
)

function onChange(event: Event) {
  const input = event.target as HTMLInputElement
  const value = clamp(Math.round(input.valueAsNumber), props.min, props.max)
  if (Number.isNaN(value) || value === props.modelValue) input.value = String(props.modelValue ?? '')
  else void save(value)
}
</script>

<template>
  <input type="number" step="1" :min="min" :max="max" :value="shown" :disabled="disabled || saving" @change="onChange" />
</template>
