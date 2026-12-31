<script setup lang="ts">
import { computed } from 'vue'
import type { Point } from '@/api/types'
import { useMapTransform } from '@/composables/useMapTransform'
import { useEditorStore } from '@/stores/editor'

/** Teilungslinie im Entstehen und Fadenkreuz der Tastaturbedienung */
const props = defineProps<{ tip: Point | null; crosshair: Point | null }>()

const editor = useEditorStore()
const { transform } = useMapTransform()
const start = computed(() => editor.splitPoints[0])
const end = computed(() => editor.splitPoints[1] ?? props.tip)
const arm = computed(() => 9 * transform.value.unit)
</script>

<template>
  <g class="draft">
    <template v-if="start">
      <circle :cx="start[0]" :cy="start[1]" :r="4 * transform.unit" />
      <line v-if="end" class="cut" :x1="start[0]" :y1="start[1]" :x2="end[0]" :y2="end[1]" />
    </template>
    <path
      v-if="crosshair"
      :d="`M${crosshair[0] - arm} ${crosshair[1]}h${2 * arm}M${crosshair[0]} ${crosshair[1] - arm}v${2 * arm}`"
    />
  </g>
</template>

<style scoped>
.draft {
  pointer-events: none;
}
.draft * {
  stroke: var(--ov-ink);
  stroke-width: 2px;
  vector-effect: non-scaling-stroke;
}
.draft circle {
  fill: var(--ov-ink);
  stroke: #fff;
}
.cut {
  stroke-dasharray: 5 4;
}
</style>
