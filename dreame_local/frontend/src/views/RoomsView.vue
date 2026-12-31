<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import TabGroup from '@/components/base/TabGroup.vue'
import InactiveMapNotice from '@/components/map/InactiveMapNotice.vue'
import MapPanel from '@/components/map/MapPanel.vue'
import MapStage from '@/components/map/MapStage.vue'
import ZonePanel from '@/components/map/ZonePanel.vue'
import ConnectionAlerts from '@/components/robot/ConnectionAlerts.vue'
import RoomPanel from '@/components/rooms/RoomPanel.vue'
import { usePolling } from '@/composables/usePolling'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'

const MAP_POLL_MS = 5000
/** Der Roboter wurde um eine neue Karte gebeten. */
const PENDING_POLL_MS = 2000
const MOVING_POLL_MS = 1500

const { t } = useI18n()
const robot = useRobotStore()
const map = useMapStore()
const editor = useEditorStore()

usePolling(map.load, () => (map.pending ? PENDING_POLL_MS : MAP_POLL_MS))
usePolling(
  async () => {
    if (robot.isMoving) await map.trackRobot()
  },
  () => (robot.isMoving ? MOVING_POLL_MS : MAP_POLL_MS),
  { immediate: false },
)
onBeforeUnmount(() => editor.setTool(null))

const tab = ref<'rooms' | 'zones' | 'map'>('rooms')
const tabs = computed(() => [
  { id: 'rooms' as const, label: t('rooms.title'), icon: 'rooms' },
  { id: 'zones' as const, label: t('rooms.zones'), icon: 'zones' },
  { id: 'map' as const, label: t('rooms.map'), icon: 'map' },
])
</script>

<template>
  <main id="main" class="editor" tabindex="-1">
    <h1 class="sr-only">{{ t('nav.rooms') }}</h1>
    <MapStage />
    <aside class="side" :aria-label="t('rooms.tools')">
      <ConnectionAlerts />
      <InactiveMapNotice />
      <TabGroup v-model="tab" :tabs="tabs" :label="t('rooms.tabs')">
        <template #rooms><RoomPanel /></template>
        <template #zones><ZonePanel /></template>
        <template #map><MapPanel /></template>
      </TabGroup>
    </aside>
  </main>
</template>

<style scoped>
.editor {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0 max(0.75rem, env(safe-area-inset-right)) 5rem max(0.75rem, env(safe-area-inset-left));
}
.side {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.75rem;
  align-content: start;
  padding-top: 0.25rem;
}
@media (min-width: 60rem) {
  /* Fensterhoch: Karte links, rechts scrollt nur der Bereich selbst. */
  .editor {
    display: grid;
    flex: 1 1 0;
    grid-template-rows: minmax(0, 1fr);
    grid-template-columns: minmax(0, 1fr) 30rem;
    gap: 1.25rem;
    min-height: 30rem;
    padding-bottom: 1rem;
  }
  .side {
    display: flex;
    flex-direction: column;
    min-height: 0;
    overflow: hidden;
  }
  .side :deep([role='tabpanel']) {
    flex: 1 1 auto;
    min-height: 0;
    padding-right: 0.25rem;
    overflow: auto;
  }
}
</style>
