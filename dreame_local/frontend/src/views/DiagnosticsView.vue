<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useText } from '@/composables/useText'
import AlertBox from '@/components/base/AlertBox.vue'
import AppButton from '@/components/base/AppButton.vue'
import CardBox from '@/components/base/CardBox.vue'
import TabGroup from '@/components/base/TabGroup.vue'
import EventList from '@/components/diagnostics/EventList.vue'
import PropertyTable from '@/components/diagnostics/PropertyTable.vue'
import UploadTable from '@/components/diagnostics/UploadTable.vue'
import JsonViewer from '@/components/json/JsonViewer.vue'
import PageLayout from '@/components/layout/PageLayout.vue'
import RobotCommands from '@/components/robot/RobotCommands.vue'
import { usePolling } from '@/composables/usePolling'
import { useDiagnosticsStore } from '@/stores/diagnostics'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'

const POLL_MS = 5000

const { t, text } = useText()
const robot = useRobotStore()
const settings = useSettingsStore()
const diagnostics = useDiagnosticsStore()

const tab = ref<'properties' | 'events' | 'uploads'>('properties')
const tabs = computed(() => [
  { id: 'properties' as const, label: t('diagnostics.properties') },
  { id: 'events' as const, label: t('diagnostics.events') },
  { id: 'uploads' as const, label: t('diagnostics.uploads') },
])
const summary = computed(() => {
  const [latest] = diagnostics.events
  const n = diagnostics.events.length
  return latest ? t('diagnostics.summary', { n, time: latest.ts }, n) : t('diagnostics.noEvents')
})

usePolling(async () => {
  if (settings.autoRefreshEvents || !diagnostics.data) await diagnostics.load()
}, POLL_MS)

robot.withProps = true
onMounted(robot.refresh)
onBeforeUnmount(() => (robot.withProps = false))

const requesting = ref(false)
async function requestMap() {
  requesting.value = true
  if (await robot.requestMap()) await diagnostics.load()
  requesting.value = false
}
const refresh = () => Promise.all([robot.refresh(), diagnostics.load()])
</script>

<template>
  <PageLayout :title="t('diagnostics.title')" :class="{ fitted: tab === 'properties' }">
    <template #title><small>{{ summary }}</small></template>
    <div class="tools" role="toolbar" :aria-label="t('diagnostics.toolbar')">
      <RobotCommands size="sm" @sent="diagnostics.load" />
      <div class="group">
        <AppButton size="sm" icon="refresh" @click="refresh">{{ t('diagnostics.refresh') }}</AppButton>
        <AppButton size="sm" icon="map" :busy="requesting" @click="requestMap">{{ t('job.requestMap') }}</AppButton>
        <AppButton size="sm" icon="check" @click="diagnostics.runMapCheck">{{ t('diagnostics.checkMap') }}</AppButton>
      </div>
    </div>
    <AlertBox v-if="diagnostics.failed" kind="err">{{ t('diagnostics.failed') }}</AlertBox>
    <CardBox v-if="diagnostics.mapCheck" role="status">
      <p>{{ text(diagnostics.mapCheck.message) }}</p>
      <JsonViewer v-if="diagnostics.mapCheck.result" :value="diagnostics.mapCheck.result" toolbar />
    </CardBox>
    <CardBox :title="t('diagnostics.clients')">
      <p v-if="!diagnostics.clients.length">{{ t('diagnostics.noClients') }}</p>
      <ul>
        <li v-for="client in diagnostics.clients" :key="client.client_id" class="client">
          <span>{{ client.client_id }}</span>
          <span>{{ client.peer }}</span>
          <span>{{ client.topics?.join(', ') }}</span>
        </li>
      </ul>
    </CardBox>
    <TabGroup v-model="tab" :tabs="tabs" :label="t('diagnostics.tabs')">
      <template #properties><PropertyTable /></template>
      <template #events><EventList /></template>
      <template #uploads><UploadTable /></template>
    </TabGroup>
  </PageLayout>
</template>

<style scoped>
main {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.8rem;
}
/* Fensterhoch: In den Eigenschaften scrollt nur die Tabelle. */
.fitted {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  padding-bottom: 1rem;
}
.fitted :deep([role='tabpanel']) {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
}
small {
  margin-left: 0.6rem;
  color: var(--muted);
  font-size: 0.875rem;
  font-weight: 400;
}
.tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem 1.5rem;
}
.group {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
.client {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem 1rem;
  padding: 0.3rem 0;
  border-bottom: 1px solid var(--line);
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}
.client:last-child {
  border-bottom: 0;
}
</style>
