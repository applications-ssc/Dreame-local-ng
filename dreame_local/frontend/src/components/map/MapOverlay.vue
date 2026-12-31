<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MapData } from '@/api/types'
import { useMapDrawing } from '@/composables/useMapDrawing'
import { provideMapTransform } from '@/composables/useMapTransform'
import { pointsAttribute } from '@/lib/geometry'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'
import DraftLayer from './DraftLayer.vue'
import HandleLayer from './HandleLayer.vue'
import MarkerLayer from './MarkerLayer.vue'
import RobotSymbol from './RobotSymbol.vue'
import RoomLayer from './RoomLayer.vue'
import ZoneLayer from './ZoneLayer.vue'

/** Alles über dem Kartenbild, gezeichnet in dessen Pixeln */
const props = defineProps<{ map: MapData; scale: number; zoom: number }>()

const { t } = useI18n()
const store = useMapStore()
const robot = useRobotStore()
const overlay = useTemplateRef<SVGSVGElement>('overlay')
const { isDrawing, crosshair, tip, toMapPoint, abort } = useMapDrawing(overlay)
defineExpose({ abort })

const transform = computed(() => {
  const unit = 1 / props.scale
  return { unit, labelUnit: unit * props.zoom ** 0.15, rotation: store.rotation }
})
provideMapTransform(transform)
const path = computed(() => pointsAttribute(store.position.path))
</script>

<template>
  <svg
    ref="overlay"
    class="overlay"
    :class="{ drawing: isDrawing }"
    :style="{ '--label-unit': transform.labelUnit }"
    :viewBox="`0 0 ${map.width} ${map.height}`"
    preserveAspectRatio="none"
    :role="isDrawing ? 'application' : 'group'"
    :aria-label="t(isDrawing ? 'map.drawArea' : 'map.overlay')"
    :tabindex="isDrawing ? 0 : -1"
    @mousedown.prevent
  >
    <RoomLayer />
    <ZoneLayer :map="map" />
    <polyline class="path" :points="path" />
    <MarkerLayer v-if="map.markers" :markers="map.markers" />
    <RobotSymbol v-if="store.position.robot" :robot="store.position.robot" :moving="robot.isMoving" />
    <DraftLayer :tip="tip" :crosshair="crosshair" />
    <HandleLayer :map="map" :to-map-point="toMapPoint" />
  </svg>
</template>

<style scoped>
.overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  cursor: pointer;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
}
.drawing {
  cursor: crosshair;
}
.path {
  fill: none;
  stroke: var(--path);
  stroke-width: 2px;
  stroke-opacity: 0.9;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
  pointer-events: none;
}
.overlay:focus-visible {
  outline-offset: -3px;
}
.overlay :deep(text) {
  pointer-events: none;
  fill: #fff;
  stroke: rgb(0 0 0 / 0.8);
  stroke-width: calc(var(--label-unit) * 3px);
  stroke-linejoin: round;
  paint-order: stroke;
  text-anchor: middle;
  dominant-baseline: central;
  font: 700 calc(var(--label-unit) * var(--label-size, 12px)) / 1 var(--font);
}
</style>
