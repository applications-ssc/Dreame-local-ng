<script setup lang="ts">
import { computed } from 'vue'
import { useCommit } from '@/composables/useCommit'
import { useText } from '@/composables/useText'
import { WETNESS, wetnessBand } from '@/lib/rooms'

/** Wischfeuchtigkeit 1 bis 32; `commit` läuft erst nach dem Loslassen. */
const props = defineProps<{
  modelValue: number
  label: string
  disabled?: boolean
  commit: (value: number) => unknown
}>()

const { t, label: labelOf } = useText()
const { shown, saving, preview, save } = useCommit(
  () => props.modelValue,
  () => props.commit,
)
const valueText = computed(() =>
  t('param.wetnessValue', { value: shown.value, label: labelOf('enum.water', wetnessBand(shown.value)) }),
)
const valueOf = (event: Event) => Number((event.target as HTMLInputElement).value)
</script>

<template>
  <div class="slider">
    <input
      type="range"
      :min="WETNESS.min"
      :max="WETNESS.max"
      :value="shown"
      :disabled="disabled || saving"
      :aria-label="label"
      :aria-valuetext="valueText"
      @input="preview(valueOf($event))"
      @change="save(valueOf($event))"
    />
    <output>{{ valueText }}</output>
  </div>
</template>

<style scoped>
.slider {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  min-height: var(--field-h);
}
input {
  flex: 1 1 9rem;
  min-width: 7rem;
  margin: 0;
}
output {
  min-width: 8.5rem;
  font-size: 0.875rem;
  font-weight: 600;
}
</style>
