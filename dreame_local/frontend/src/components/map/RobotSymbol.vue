<script setup lang="ts">
import { useId } from 'vue'
import type { RobotMarker } from '@/api/types'
import { useMapTransform } from '@/composables/useMapTransform'

defineProps<{ robot: RobotMarker; moving: boolean }>()

const cone = useId()
const { transform } = useMapTransform()
</script>

<template>
  <g
    class="robot"
    :transform="`translate(${robot.px} ${robot.py}) rotate(${-robot.a}) scale(${transform.labelUnit})`"
  >
    <defs>
      <radialGradient :id="cone" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="46">
        <stop offset="0.15" stop-color="#fff" stop-opacity="0.9" />
        <stop offset="1" stop-color="#fff" stop-opacity="0" />
      </radialGradient>
    </defs>
    <path class="cone" d="M0 0L40 -23A46 46 0 0 1 40 23Z" :fill="`url(#${cone})`" />
    <circle v-if="moving" class="pulse" r="11" />
    <circle class="body" r="9" />
  </g>
</template>

<style scoped>
.robot {
  pointer-events: none;
}
.cone {
  filter: drop-shadow(0 0 1.5px rgb(20 24 28 / 0.55));
}
.body {
  fill: #fff;
  stroke: var(--ov-ink);
  stroke-width: 2px;
  vector-effect: non-scaling-stroke;
}
.pulse {
  fill: var(--ov-ink);
  fill-opacity: 0.18;
  animation: pulse 1.6s ease-out infinite;
}
@keyframes pulse {
  from {
    transform: scale(1);
    opacity: 1;
  }
  to {
    transform: scale(2.2);
    opacity: 0;
  }
}
</style>
