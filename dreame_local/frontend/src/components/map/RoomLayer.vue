<script setup lang="ts">
import { computed } from 'vue'
import type { Room } from '@/api/types'
import { iconHref } from '@/assets/icons'
import { useMapTransform } from '@/composables/useMapTransform'
import { useText } from '@/composables/useText'
import { isSideways, screenOffset } from '@/lib/geometry'
import { WOOD } from '@/lib/rooms'
import { useEditorStore } from '@/stores/editor'
import { roomLabel, useMapStore } from '@/stores/map'
import { useSettingsStore } from '@/stores/settings'

const ARROW = 'M-10 0h20M-10 0l3.5-3.5M-10 0l3.5 3.5M10 0l-3.5-3.5M10 0l-3.5 3.5'
/** Mittlere Zeichenbreite der Beschriftung in Bildschirmpixeln */
const CHAR_WIDTH = 7.4
const ICON_SIZE = 27

const { t, text } = useText()
const map = useMapStore()
const editor = useEditorStore()
const settings = useSettingsStore()
const { transform, upright } = useMapTransform()

/** Name, gekürzter Name, ID oder nichts, je nach Platz */
function fitLabel(name: string, id: number, width: number, height: number) {
  if (height < 16) return ''
  const fit = Math.floor((width - 8) / CHAR_WIDTH)
  if (fit >= name.length) return name
  if (fit >= 8) return `${name.slice(0, fit - 1)}…`
  return width >= String(id).length * 8 + 10 ? String(id) : ''
}

function shapeOf(room: Room) {
  const { labelUnit, rotation } = transform.value
  const [x1, y1, x2, y2] = room.bbox
  const width = Math.max(1, x2 - x1)
  const height = Math.max(1, y2 - y1)
  const center = [(x1 + x2) / 2, (y1 + y2) / 2] as const
  const [screenWidth, screenHeight] = (isSideways(rotation) ? [height, width] : [width, height]).map(
    (length) => length / labelUnit,
  ) as [number, number]
  const name = text(roomLabel(room))
  const label = fitLabel(name, room.id, screenWidth, screenHeight)

  // Raumtyp über, Bodenrichtung unter dem Namen, vom Bildschirm aus gesehen
  const { type, floor_code: floor, direction_code: direction } = room.attrs
  const above = screenOffset(rotation, 0, label ? -25 * labelUnit : 0)
  const below = screenOffset(rotation, 0, label ? 16 * labelUnit : 0)
  const iconSize = ICON_SIZE * labelUnit
  return {
    id: room.id,
    color: room.color,
    rect: { x: x1, y: y1, width, height },
    center,
    label,
    title: t('room.title', { name, id: room.id }),
    icon: type && type < 16 && screenWidth >= 38 && screenHeight >= (label ? 68 : 40)
      ? { type, x: center[0] + above[0], y: center[1] + above[1], size: iconSize }
      : null,
    arrow: floor === WOOD && (direction === 0 || direction === 1) && screenWidth >= 34 && screenHeight >= (label ? 38 : 24)
      ? {
          vertical: direction === 1,
          transform: `translate(${center[0] + below[0]} ${center[1] + below[1]}) scale(${labelUnit})${direction === 1 ? ' rotate(90)' : ''}`,
        }
      : null,
  }
}
const shapes = computed(() => map.visibleRooms.map(shapeOf))
const showsArrows = computed(() => !settings.hiddenMarkers.includes('dir'))

function onClick(id: number) {
  if (!editor.tool) editor.toggle(id)
}
</script>

<template>
  <g
    v-for="shape in shapes"
    :key="shape.id"
    class="room"
    :class="{ selected: editor.selected.includes(shape.id) }"
    :data-id="shape.id"
    @click="onClick(shape.id)"
  >
    <title>{{ shape.title }}</title>
    <rect v-bind="shape.rect" :style="{ fill: shape.color }" />
    <text v-if="shape.label" :x="shape.center[0]" :y="shape.center[1]" :transform="upright(...shape.center)">{{ shape.label }}</text>
    <use
      v-if="shape.icon"
      class="type"
      :href="iconHref(`rt-${shape.icon.type}`)"
      :x="shape.icon.x - shape.icon.size / 2"
      :y="shape.icon.y - shape.icon.size / 2"
      :width="shape.icon.size"
      :height="shape.icon.size"
      :transform="upright(shape.icon.x, shape.icon.y)"
    />
    <g v-if="shape.arrow && showsArrows" class="arrow" :transform="shape.arrow.transform">
      <title>{{ t(shape.arrow.vertical ? 'map.floorVertical' : 'map.floorHorizontal') }}</title>
      <path class="halo" :d="ARROW" />
      <path class="core" :d="ARROW" />
    </g>
  </g>
</template>

<style scoped>
.room rect {
  fill-opacity: 0.22;
  stroke: rgb(0 0 0 / 0.5);
  stroke-width: 1px;
  vector-effect: non-scaling-stroke;
  cursor: inherit;
  transition: fill-opacity 0.12s;
}
.room:hover rect {
  fill-opacity: 0.4;
}
.room.selected rect {
  fill-opacity: 0.45;
  stroke: var(--ov-sel);
  stroke-width: 3px;
}
.type {
  color: #fff;
  pointer-events: none;
  filter: drop-shadow(0 0 1.5px rgb(0 0 0 / 0.9)) drop-shadow(0 0 1px rgb(0 0 0 / 0.9));
}
.arrow {
  pointer-events: none;
}
.arrow path {
  fill: none;
  stroke-linecap: round;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
}
.halo {
  stroke: rgb(0 0 0 / 0.8);
  stroke-width: 4.5px;
}
.core {
  stroke: #fff;
  stroke-width: 2px;
}
</style>
