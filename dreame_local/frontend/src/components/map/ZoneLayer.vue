<script setup lang="ts">
import { computed, useId } from 'vue'
import type { Line, MapData } from '@/api/types'
import { useMapTransform } from '@/composables/useMapTransform'
import { useText } from '@/composables/useText'
import { isSideways, lineToPixels, screenOffset } from '@/lib/geometry'
import { ZONE_KINDS, type ZoneKind } from '@/lib/zonedraw'
import { useEditorStore } from '@/stores/editor'

const { map } = defineProps<{ map: MapData }>()
const CHAR_WIDTH = 6.6

const { t } = useText()
const editor = useEditorStore()
const { transform, upright } = useMapTransform()
const hatch = useId()

function shapeOf(kind: ZoneKind, line: Line, index: number) {
  const [x1, y1, x2, y2] = lineToPixels(map, line)
  const shape = { key: `${kind}${index}`, kind, editing: editor.isEditing(kind, index) }
  if (kind === 'wall') return { ...shape, line: { x1, y1, x2, y2 } }

  const { labelUnit, rotation } = transform.value
  const rect = { x: Math.min(x1, x2), y: Math.min(y1, y2), width: Math.max(0.5, Math.abs(x2 - x1)), height: Math.max(0.5, Math.abs(y2 - y1)) }
  const [width, height] = isSideways(rotation) ? [rect.height, rect.width] : [rect.width, rect.height]
  const label = t('zones.numbered', { kind: t(`enum.zone.${kind}`), n: index + 1 })
  const fits = width / labelUnit >= label.length * CHAR_WIDTH + 8 && height / labelUnit >= 18
  // Beschriftung am oberen Rand, wie er auf dem Bildschirm erscheint
  const [dx, dy] = screenOffset(rotation, 0, 11 * labelUnit - height / 2)
  const at = { x: rect.x + rect.width / 2 + dx, y: rect.y + rect.height / 2 + dy }
  return { ...shape, rect, label: fits ? { ...at, text: label, transform: upright(at.x, at.y) } : null }
}
const shapes = computed(() =>
  ZONE_KINDS.flatMap((kind) => editor.zones[kind].map((line, index) => shapeOf(kind, line, index))),
)
</script>

<template>
  <defs>
    <pattern :id="hatch" width="8" height="8" patternUnits="userSpaceOnUse" :patternTransform="`rotate(45) scale(${transform.unit})`">
      <line x1="0" y1="0" x2="0" y2="8" class="hatch" />
    </pattern>
  </defs>
  <g v-for="shape in shapes" :key="shape.key" class="zone" :class="[shape.kind, { editing: shape.editing }]">
    <template v-if="'rect' in shape">
      <rect v-bind="shape.rect" :style="shape.kind === 'nogo' ? { fill: `url(#${hatch})` } : undefined" />
      <text v-if="shape.label" :x="shape.label.x" :y="shape.label.y" :transform="shape.label.transform">{{ shape.label.text }}</text>
    </template>
    <template v-else>
      <line v-bind="shape.line" class="halo" />
      <line v-bind="shape.line" class="core" />
    </template>
  </g>
</template>

<style scoped>
.zone {
  pointer-events: none;
}
.zone text {
  --label-size: 11px;
  font-weight: 650;
}
.zone rect {
  stroke-width: 2px;
  vector-effect: non-scaling-stroke;
}
.editing rect {
  stroke-width: 3px;
}
.hatch {
  stroke: var(--z-nogo);
  stroke-width: 2.4;
  stroke-opacity: 0.75;
}
.nogo rect {
  stroke: var(--z-nogo);
}
.nomop rect {
  fill: color-mix(in srgb, var(--z-nomop) 25%, transparent);
  stroke: var(--z-nomop);
  stroke-dasharray: 6 4;
}
.clean rect {
  fill: color-mix(in srgb, var(--z-clean) 25%, transparent);
  stroke: var(--z-clean);
}
.halo,
.core {
  stroke-linecap: round;
  vector-effect: non-scaling-stroke;
}
.halo {
  stroke: #fff;
  stroke-width: 6px;
  stroke-opacity: 0.9;
}
.core {
  stroke: var(--ov-ink);
  stroke-width: 3px;
}
.editing .core {
  stroke: var(--accent);
}
</style>
