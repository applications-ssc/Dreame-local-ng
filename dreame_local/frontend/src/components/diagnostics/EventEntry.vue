<script setup lang="ts">
import type { RobotEvent } from '@/api/types'
import JsonViewer from '@/components/json/JsonViewer.vue'
import { eventBody } from '@/lib/events'

/** Zeit, Art und Inhalt; Ergebnisse zu einem Befehl nutzen dieselbe Zeile ohne Art. */
defineProps<{ event: RobotEvent; result?: boolean }>()
</script>

<template>
  <div class="entry" :class="{ result }">
    <div class="head">
      <time>{{ event.ts }}</time>
      <b v-if="!result">{{ event.kind }}</b>
      <slot />
    </div>
    <JsonViewer class="body" :value="eventBody(event)" />
  </div>
</template>

<style scoped>
.entry {
  display: grid;
  grid-template-columns: 6rem minmax(0, 1fr);
  gap: 0.1rem 0.75rem;
}
.head {
  display: contents;
}
time {
  color: var(--muted);
  font-size: 0.8125rem;
}
b {
  font: 600 0.8125rem var(--mono);
  overflow-wrap: anywhere;
}
.body {
  grid-column: 2;
}
.result {
  margin: 0.2rem 0 0 6.75rem;
  padding-left: 0.6rem;
  border-left: 2px solid var(--line);
}
@media (max-width: 34rem) {
  .entry {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .body {
    grid-column: 1 / -1;
  }
  .result {
    margin-left: 0.6rem;
  }
}
</style>
