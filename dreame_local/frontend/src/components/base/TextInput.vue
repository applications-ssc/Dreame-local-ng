<script setup lang="ts">
import { useTemplateRef } from 'vue'

defineProps<{ type?: 'text' | 'search' }>()
const model = defineModel<string>({ required: true })
const input = useTemplateRef('input')
defineExpose({
  focus: () => input.value?.focus(),
  select: () => input.value?.select(),
})
</script>

<template>
  <input ref="input" v-model="model" :type="type ?? 'text'" autocomplete="off" />
</template>

<style scoped>
input {
  width: 100%;
  min-height: var(--field-h);
  padding: 0.45rem 0.75rem;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  caret-color: var(--accent);
}
</style>
