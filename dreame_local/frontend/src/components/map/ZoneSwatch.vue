<script setup lang="ts">
import type { ZoneKind } from '@/lib/zonedraw'

/** Muster einer Zonenart wie auf der Karte */
defineProps<{ kind: ZoneKind }>()
</script>

<template><span class="swatch" :class="kind" aria-hidden="true" /></template>

<style scoped>
.swatch {
  flex: none;
  width: 1.1rem;
  height: 1.1rem;
  border: 2px solid;
  border-radius: 4px;
}
.nogo {
  border-color: var(--z-nogo);
  background: repeating-linear-gradient(
    45deg,
    color-mix(in srgb, var(--z-nogo) 33%, transparent) 0 3px,
    transparent 3px 6px
  );
}
.nomop {
  border: 2px dashed var(--z-nomop);
  background: color-mix(in srgb, var(--z-nomop) 25%, transparent);
}
.wall {
  width: 1.2rem;
  height: 0;
  border: 0;
  border-top: 3px solid var(--ink);
  border-radius: 0;
  transform: rotate(-30deg);
}
.clean {
  border-color: var(--z-clean);
  background: color-mix(in srgb, var(--z-clean) 25%, transparent);
}
</style>
