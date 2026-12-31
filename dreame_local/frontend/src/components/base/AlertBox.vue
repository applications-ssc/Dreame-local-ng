<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ kind: 'warn' | 'err'; title?: string }>()
</script>

<template>
  <div class="alert" :class="kind" :role="kind === 'err' ? 'alert' : 'status'">
    <AppIcon name="alert" class="alert-icon" />
    <div>
      <strong v-if="title">{{ title }}</strong>
      <div><slot /></div>
    </div>
  </div>
</template>

<style scoped>
.alert {
  display: flex;
  gap: 0.6rem;
  align-items: flex-start;
  padding: 0.7rem 0.9rem;
  border: 1px solid;
  border-radius: var(--r-sm);
  font-size: 0.9375rem;
}
.alert-icon {
  margin-top: 0.1rem;
}
.warn {
  background: var(--warn-soft);
  border-color: var(--warn);
}
.err {
  background: var(--danger-soft);
  border-color: var(--danger);
}
.warn .alert-icon {
  color: var(--warn);
}
.err .alert-icon {
  color: var(--danger);
}
</style>
