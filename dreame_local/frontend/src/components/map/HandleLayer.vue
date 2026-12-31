<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import type { MapData, Point } from '@/api/types'
import { useMapTransform } from '@/composables/useMapTransform'
import { mapToPixel } from '@/lib/geometry'
import { handlesOf, type HandleId } from '@/lib/zonedraw'
import { useEditorStore } from '@/stores/editor'

/** Griffe der Zone in Bearbeitung */
const props = defineProps<{ map: MapData; toMapPoint: (event: PointerEvent) => Point }>()

const editor = useEditorStore()
const { transform } = useMapTransform()
const handles = computed(() => {
  if (!editor.editing) return []
  const { kind, index } = editor.editing
  const line = editor.zones[kind][index]
  return line ? handlesOf(line, kind).map(({ id, point }) => ({ id, at: mapToPixel(props.map, ...point) })) : []
})

const dragged = ref<HandleId | null>(null)
let stop: (() => void) | null = null
function startDrag(event: PointerEvent, id: HandleId) {
  if (event.button !== 0 || stop || editor.phase !== 'idle') return
  event.preventDefault()
  event.stopPropagation()
  dragged.value = id
  const { pointerId } = event
  const move = (next: PointerEvent) => {
    if (next.pointerId === pointerId) editor.dragHandle(id, props.toMapPoint(next))
  }
  const end = (next: PointerEvent) => {
    if (next.pointerId === pointerId) stop?.()
  }
  // Am Fenster, damit der Griff auch außerhalb der Karte folgt.
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', end)
  window.addEventListener('pointercancel', end)
  stop = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', end)
    window.removeEventListener('pointercancel', end)
    dragged.value = stop = null
  }
}
onBeforeUnmount(() => stop?.())
</script>

<template>
  <g :class="{ blocked: editor.phase !== 'idle' }">
    <g v-for="{ id, at } in handles" :key="id" class="handle" :class="{ dragged: dragged === id }" :data-handle="id">
      <circle class="grip" :cx="at[0]" :cy="at[1]" :r="16 * transform.unit" @pointerdown="startDrag($event, id)" />
      <circle class="dot" :cx="at[0]" :cy="at[1]" :r="6 * transform.unit" />
    </g>
  </g>
</template>

<style scoped>
.grip {
  fill: transparent;
  cursor: grab;
  touch-action: none;
}
.blocked .grip {
  pointer-events: none;
}
.dot {
  fill: #fff;
  stroke: var(--ov-ink);
  stroke-width: 2.5px;
  vector-effect: non-scaling-stroke;
  pointer-events: none;
}
.grip:hover + .dot,
.dragged .dot {
  fill: var(--accent);
}
</style>
