<script setup lang="ts">
import { computed } from 'vue'
import { useMapTransform } from '@/composables/useMapTransform'

/** Symbol fester Größe auf der Karte, das auf Antippen seine Beschriftung zeigt. */
const props = defineProps<{ x: number; y: number; label: string }>()
const emit = defineEmits<{ toggle: [] }>()

const { transform } = useMapTransform()
const placed = computed(() => {
  const { labelUnit, rotation } = transform.value
  return `translate(${props.x} ${props.y}) scale(${labelUnit}) rotate(${rotation})`
})
</script>

<template>
  <g
    class="marker"
    role="button"
    tabindex="0"
    :aria-label="label"
    :transform="placed"
    @click.stop="emit('toggle')"
    @keydown.enter.prevent="emit('toggle')"
    @keydown.space.prevent="emit('toggle')"
  >
    <slot />
  </g>
</template>

<style scoped>
.marker {
  outline: none;
  cursor: pointer;
}
.marker:focus-visible :slotted(circle:first-of-type) {
  stroke: var(--focus);
  stroke-width: 3px;
}
</style>
