<script setup lang="ts">
import { useId } from 'vue'

defineProps<{ label: string; hint?: string; inline?: boolean }>()
const id = useId()
</script>

<template>
  <div class="field" :class="{ inline }">
    <label :for="id">{{ label }}</label>
    <slot :id="id" :described-by="hint ? `${id}-hint` : undefined" />
    <small v-if="hint" :id="`${id}-hint`">{{ hint }}</small>
  </div>
</template>

<style scoped>
.field {
  display: grid;
  gap: 0.3rem;
  min-width: 0;
}
.field.inline {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}
label {
  flex: none;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--muted);
}
small {
  color: var(--muted);
}
</style>
