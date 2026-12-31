<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MapData } from '@/api/types'
import AppButton from '@/components/base/AppButton.vue'
import { WOOD } from '@/lib/rooms'
import { useMapStore } from '@/stores/map'
import { MARKER_LAYERS, useSettingsStore, type MarkerLayer } from '@/stores/settings'

/** Schaltet die Ebenen der Karte; nur vorhandene werden angeboten. */
const props = defineProps<{ map: MapData }>()

const ICONS: Record<MarkerLayer, string> = {
  charger: 'mk-bolt', carpet: 'mk-carpet', furn: 'mk-furn', obs: 'mk-obs', pt: 'mk-target', dir: 'mk-dir',
}

const { t } = useI18n()
const store = useMapStore()
const settings = useSettingsStore()
const layers = computed(() => {
  const { charger, carpets, furniture, obstacles, points } = props.map.markers ?? {}
  const present: Record<MarkerLayer, boolean> = {
    charger: Boolean(charger),
    carpet: Boolean(carpets?.length),
    furn: Boolean(furniture?.length),
    obs: Boolean(obstacles?.length),
    pt: Boolean(points?.length),
    dir: store.visibleRooms.some(({ attrs }) => attrs.floor_code === WOOD && attrs.direction_code != null),
  }
  return MARKER_LAYERS.filter((layer) => present[layer])
})
</script>

<template>
  <div v-if="layers.length" class="legend" role="group" :aria-label="t('map.legend')">
    <AppButton
      v-for="layer in layers"
      :key="layer"
      class="layer"
      size="sm"
      variant="quiet"
      :icon="ICONS[layer]"
      :pressed="!settings.hiddenMarkers.includes(layer)"
      :label="t(`enum.marker.${layer}`)"
      @click="settings.toggleMarker(layer)"
    >
      <span class="name">{{ t(`enum.marker.${layer}`) }}</span>
    </AppButton>
  </div>
</template>

<style scoped>
.legend {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  gap: 0.25rem;
  min-width: 0;
}
.layer {
  gap: 0.3rem;
  padding-inline: 0.5rem;
}
.layer[aria-pressed='false'] {
  color: var(--muted);
}
@media (max-width: 40rem) {
  .layer {
    min-width: 2.5rem;
  }
  .name {
    display: none;
  }
}
</style>
