<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ icon?: string; tone?: 'ok' | 'warn' | 'danger' | 'neutral' }>()
</script>

<template>
  <span class="pill" :class="tone" role="status">
    <AppIcon v-if="icon" :name="icon" class="pill-icon" />
    <span v-else class="dot" />
    <span><slot /></span>
  </span>
</template>

<style scoped>
.pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.3rem 0.75rem;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
  font-size: 0.8125rem;
  font-weight: 600;
  white-space: nowrap;
}
.pill-icon {
  width: 1rem;
  height: 1rem;
}
.dot {
  width: 0.6rem;
  height: 0.6rem;
  flex: none;
  border-radius: 50%;
  background: var(--muted);
}
.ok .dot {
  background: var(--ok);
}
.warn .dot {
  background: var(--warn);
}
.danger .dot {
  background: var(--danger);
}
.danger {
  color: var(--danger);
}
</style>
