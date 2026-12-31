<script setup lang="ts">
defineProps<{
  title: string
  /** Überschrift nur für Vorleseprogramme */
  hideTitle?: boolean
}>()
</script>

<template>
  <main id="main" tabindex="-1">
    <h1 :class="{ 'sr-only': hideTitle }">{{ title }}<slot name="title" /></h1>
    <p v-if="$slots.hint" class="hint"><slot name="hint" /></p>
    <slot />
  </main>
</template>

<style scoped>
main {
  width: 100%;
  max-width: 62rem;
  margin: 0 auto;
  padding: 0.5rem max(1rem, env(safe-area-inset-right)) 4rem max(1rem, env(safe-area-inset-left));
}
h1 {
  margin-bottom: 0.6rem;
  font-size: 1.125rem;
  font-weight: 650;
}
.hint {
  margin-bottom: 1rem;
  color: var(--muted);
  font-size: 0.875rem;
}
</style>
