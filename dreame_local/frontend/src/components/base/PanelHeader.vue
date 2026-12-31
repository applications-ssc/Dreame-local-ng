<script setup lang="ts">
defineProps<{ title: string; count?: number }>()
</script>

<template>
  <div class="head">
    <h2>{{ title }} <span v-if="count">({{ count }})</span></h2>
    <slot />
  </div>
</template>

<style scoped>
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem 0.75rem;
}
h2 {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 0.9375rem;
  font-weight: 650;
}
h2 span {
  color: var(--muted);
}
</style>
