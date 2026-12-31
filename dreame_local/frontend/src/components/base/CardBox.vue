<script setup lang="ts">
import { useId } from 'vue'

defineProps<{ title?: string }>()
const id = useId()
</script>

<template>
  <section class="card" :aria-labelledby="title ? id : undefined">
    <h2 v-if="title" :id="id">{{ title }}</h2>
    <slot />
  </section>
</template>

<style scoped>
.card {
  padding: 1rem 1.1rem;
  border: 1px solid var(--line);
  border-radius: var(--r);
  background: var(--surface);
}
h2 {
  margin-bottom: 0.8rem;
  font-size: 0.9375rem;
  font-weight: 650;
}
</style>
