<script setup lang="ts">
import { computed } from 'vue'
import type { PathStroke } from '@/api/types'
import { strokesPath } from '@/lib/geometry'

const props = defineProps<{ strokes: PathStroke[]; grid: number }>()

/** Wischbreite: 3/4 des Roboterdurchmessers. 350 mm sind für alle Modelle angenommen. */
const MOP_WIDTH_MM = 350 * 0.75

const moved = computed(() => strokesPath(props.strokes, 'move'))
const mopped = computed(() => strokesPath(props.strokes, 'mop', 'both'))
const swept = computed(() => strokesPath(props.strokes, 'sweep', 'both'))
</script>

<template>
  <g class="trail">
    <path v-if="moved" class="line moved" :d="moved" />
    <path v-if="mopped" class="mopped" :d="mopped" :stroke-width="MOP_WIDTH_MM / grid" />
    <path v-if="swept" class="line" :d="swept" />
  </g>
</template>

<style scoped>
.trail {
  fill: none;
  stroke: var(--path);
  stroke-opacity: 0.5;
  stroke-linecap: round;
  stroke-linejoin: round;
  pointer-events: none;
}
.line {
  stroke-width: 2px;
  /* Die Raumfläche darüber deckt 22 %: 0.9 × 0.78 = 0.7 sichtbar */
  stroke-opacity: 0.9;
  vector-effect: non-scaling-stroke;
}
.moved {
  stroke: var(--path-move);
  stroke-opacity: 1;
}
</style>
