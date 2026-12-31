<script setup lang="ts">
import { onClickOutside } from '@vueuse/core'
import { computed, ref, useId, useTemplateRef } from 'vue'
import type { Furniture, MapMarkers, Obstacle } from '@/api/types'
import { iconHref } from '@/assets/icons'
import { useMapTransform } from '@/composables/useMapTransform'
import { useText } from '@/composables/useText'
import { clusterObstacles, pointsAttribute, screenOffset } from '@/lib/geometry'
import { useEditorStore } from '@/stores/editor'
import { useSettingsStore, type MarkerLayer } from '@/stores/settings'
import MapMarker from './MapMarker.vue'

/** Station, Teppiche, Möbel, Zielpunkte und Hindernisse */
const { markers } = defineProps<{ markers: MapMarkers }>()

/** Hindernisse in diesem Abstand (Bildschirmpixel) teilen sich ein Symbol. */
const CLUSTER_RADIUS = 18

const { t, label } = useText()
const settings = useSettingsStore()
const editor = useEditorStore()
const { transform, upright } = useMapTransform()
const isShown = (layer: MarkerLayer) => !settings.hiddenMarkers.includes(layer)

const carpetPattern = useId()
const furniturePattern = useId()

/**
 * An einer echten Karte belegt: Die Tiefe `h` liegt in Richtung des Winkels (y nach oben), die Breite
 * quer dazu. Die Drehrichtung bei Winkeln außer 0/90/180/270 ist eine Annahme.
 */
const furniture = computed(() =>
  (markers.furniture ?? []).map((item: Furniture) => {
    const { unit } = transform.value
    const width = Math.max(item.w, 4 * unit)
    const height = Math.max(item.h, 4 * unit)
    return {
      transform: `translate(${item.px} ${item.py}) rotate(${item.a - 90})`,
      rect: { x: -width / 2, y: -height / 2, width, height, rx: Math.min(3 * unit, width / 4, height / 4) },
      title: t('map.furniture', { type: item.type, width: item.rw, height: item.rh, angle: item.a }),
    }
  }),
)

const isKnown = ({ type }: Obstacle) => type !== 'unknown' && label('enum.obstacle', type, '') !== ''
const kindName = (obstacle: Obstacle) =>
  label('enum.obstacle', isKnown(obstacle) ? obstacle.type : 'unknown')
const typeName = (obstacle: Obstacle) =>
  isKnown(obstacle) ? kindName(obstacle) : t('map.obstacleUnknown', { name: kindName(obstacle), code: obstacle.code })

const obstacles = computed(() =>
  clusterObstacles(markers.obstacles ?? [], CLUSTER_RADIUS * transform.value.unit).map(({ top, items, px, py }) => {
    const percent = top.possibility
    const more = items.length - 1
    const name = percent ? t('map.obstacleLikely', { name: typeName(top), percent }) : typeName(top)
    return {
      key: `obs${Math.round(px)}_${Math.round(py)}`,
      x: px,
      y: py,
      count: items.length,
      icon: `ob-${isKnown(top) ? top.type : 'unknown'}`,
      label: more ? t('map.obstacleMoreList', { name, n: more, list: items.slice(1).map(typeName).join(', ') }) : name,
      lines: [
        more ? t('map.obstacleMore', { name: kindName(top), n: more }) : kindName(top),
        percent ? t('map.obstacleTypeLikely', { code: top.code, percent }) : t('map.obstacleType', { code: top.code }),
      ],
    }
  }),
)

// ---- Beschriftung des angetippten Symbols
const layer = useTemplateRef('layer')
const active = ref<{ key: string; x: number; y: number; lines: string[] } | null>(null)
function toggle(key: string, x: number, y: number, lines: string[]) {
  active.value = active.value?.key === key ? null : { key, x, y, lines }
}
onClickOutside(layer, () => (active.value = null))
const caption = computed(() => {
  if (!active.value) return null
  const { x, y, lines } = active.value
  const { labelUnit, rotation } = transform.value
  const [dx, dy] = screenOffset(rotation, 0, -(18 + (lines.length - 1) * 11) * labelUnit)
  return { x: x + dx, y: y + dy, lines, transform: upright(x + dx, y + dy), start: `${-0.6 * (lines.length - 1)}em` }
})
</script>

<template>
  <defs>
    <pattern :id="carpetPattern" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
      <line x1="0" y1="0" x2="0" y2="7" class="carpet-hatch" />
    </pattern>
    <pattern :id="furniturePattern" width="8" height="8" patternUnits="userSpaceOnUse" :patternTransform="`scale(${transform.unit})`">
      <path d="M0 0h4v4h4v4h-4v-4h-4z" class="checker" />
    </pattern>
  </defs>
  <template v-if="isShown('carpet')">
    <g v-for="(carpet, index) in markers.carpets" :key="index" class="area carpet">
      <title>{{ t('map.carpet') }}</title>
      <polygon class="halo" :points="pointsAttribute(carpet.pts)" />
      <polygon class="core" :points="pointsAttribute(carpet.pts)" :style="{ fill: `url(#${carpetPattern})` }" />
    </g>
  </template>
  <template v-if="isShown('furn')">
    <g v-for="(item, index) in furniture" :key="index" class="area furniture" :transform="item.transform">
      <title>{{ item.title }}</title>
      <rect v-bind="item.rect" />
      <rect v-bind="item.rect" class="pattern" :style="{ fill: `url(#${furniturePattern})` }" />
    </g>
  </template>
  <g ref="layer" :class="{ passive: editor.tool !== null }" @keydown.esc="active = null">
    <MapMarker
      v-if="markers.charger && isShown('charger')"
      class="charger"
      :x="markers.charger.px"
      :y="markers.charger.py"
      :label="t('map.charger')"
      @toggle="toggle('charger', markers.charger.px, markers.charger.py, [t('map.charger')])"
    >
      <circle r="11" />
      <path d="M1.5 -7.5-4.5 1h4l-1 6.5 6-8.5h-4z" />
    </MapMarker>
    <template v-if="isShown('pt')">
      <MapMarker
        v-for="(point, index) in markers.points"
        :key="index"
        class="target"
        :x="point.px"
        :y="point.py"
        :label="t('map.target')"
        @toggle="toggle(`point${index}`, point.px, point.py, [t('map.target')])"
      >
        <circle class="ring-halo" r="8" />
        <circle class="ring" r="8" />
        <circle class="center" r="2.5" />
      </MapMarker>
    </template>
    <template v-if="isShown('obs')">
      <MapMarker
        v-for="obstacle in obstacles"
        :key="obstacle.key"
        class="obstacle"
        :x="obstacle.x"
        :y="obstacle.y"
        :label="obstacle.label"
        @toggle="toggle(obstacle.key, obstacle.x, obstacle.y, obstacle.lines)"
      >
        <circle r="11" />
        <use :href="iconHref(obstacle.icon)" x="-8" y="-8" width="16" height="16" />
        <template v-if="obstacle.count > 1">
          <circle class="badge" cx="9" cy="-9" r="6" />
          <text class="count" x="9" y="-9">{{ obstacle.count }}</text>
        </template>
      </MapMarker>
    </template>
  </g>
  <text v-if="caption" :x="caption.x" :y="caption.y" :transform="caption.transform">
    <tspan v-for="(line, index) in caption.lines" :key="index" :x="caption.x" :dy="index ? '1.25em' : caption.start">{{ line }}</tspan>
  </text>
</template>

<style scoped>
.area,
.passive {
  pointer-events: none;
}
.area * {
  vector-effect: non-scaling-stroke;
}
.carpet-hatch {
  stroke: var(--ov-ink);
  stroke-width: 1.2;
  stroke-opacity: 0.55;
}
.checker {
  fill: var(--ov-ink);
  fill-opacity: 0.32;
}
.carpet polygon {
  stroke-linejoin: round;
}
.carpet .halo {
  fill: none;
  stroke: #fff;
  stroke-width: 3.5px;
  stroke-opacity: 0.7;
}
.carpet .core {
  stroke: var(--ov-ink);
  stroke-width: 1.25px;
  stroke-opacity: 0.8;
}
.furniture rect {
  fill: rgb(255 255 255 / 0.28);
  stroke: var(--ov-ink);
  stroke-width: 1.25px;
  stroke-opacity: 0.65;
}
.furniture .pattern {
  stroke: none;
}
circle {
  vector-effect: non-scaling-stroke;
}
.charger circle {
  fill: var(--ov-ink);
  stroke: #fff;
  stroke-width: 2px;
}
.charger path {
  fill: #fff;
}
.target .ring-halo {
  fill: none;
  stroke: #fff;
  stroke-width: 5px;
  stroke-opacity: 0.85;
}
.target .ring {
  fill: none;
  stroke: var(--z-clean);
  stroke-width: 2.5px;
}
.target .center {
  fill: var(--z-clean);
  stroke: #fff;
  stroke-width: 1px;
}
.obstacle circle {
  fill: var(--warn);
  stroke: #fff;
  stroke-width: 2px;
}
.obstacle use {
  color: var(--bg);
  fill: none;
  stroke: currentColor;
  stroke-width: 1.9;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.obstacle .badge {
  fill: var(--ink);
  stroke: var(--bg);
  stroke-width: 1.5px;
}
.obstacle .count {
  fill: var(--bg);
  stroke: none;
  font-size: 9px;
}
</style>
