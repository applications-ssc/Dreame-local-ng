<script setup lang="ts">
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import AppSelect from '@/components/base/AppSelect.vue'
import AppSwitch from '@/components/base/AppSwitch.vue'
import FormField from '@/components/base/FormField.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import JsonFormatSwitch from '@/components/json/JsonFormatSwitch.vue'
import { useCopy } from '@/composables/useCopy'
import { groupText } from '@/lib/events'
import { useDiagnosticsStore } from '@/stores/diagnostics'
import { EVENT_LIMITS, useSettingsStore } from '@/stores/settings'
import EventEntry from './EventEntry.vue'

const { t } = useI18n()
const settings = useSettingsStore()
const diagnostics = useDiagnosticsStore()
const copy = useCopy()

const limits = EVENT_LIMITS.map((value) => ({ value, label: String(value) }))
/** Schlüssel aus dem Inhalt, damit Aufgeklapptes offen bleibt, wenn oben neue Ereignisse dazukommen. */
const entries = computed(() => {
  const seen = new Map<string, number>()
  return diagnostics.eventGroups.map((group) => {
    const content = JSON.stringify(group.event)
    const count = (seen.get(content) ?? 0) + 1
    seen.set(content, count)
    return { key: `${count} ${content}`, group }
  })
})

watch(
  () => settings.autoRefreshEvents,
  (on) => {
    if (on) void diagnostics.load()
  },
)
</script>

<template>
  <PanelHeader :title="t('diagnostics.events')">
    <JsonFormatSwitch />
    <AppSwitch v-model="settings.autoRefreshEvents" :label="t('diagnostics.autoRefresh')" />
    <FormField v-slot="{ id }" :label="t('diagnostics.show')" inline>
      <AppSelect :id="id" v-model="settings.eventLimit" :options="limits" />
    </FormField>
    <AppButton
      icon="copy"
      variant="quiet"
      size="sm"
      :label="t('diagnostics.copyAll')"
      :disabled="!entries.length"
      @click="copy(diagnostics.eventGroups.map(groupText).join('\n'))"
    />
  </PanelHeader>
  <p v-if="!entries.length">{{ t('diagnostics.noEvents') }}</p>
  <ul v-else class="events">
    <li v-for="{ key, group } in entries" :key="key">
      <EventEntry :event="group.event" />
      <AppButton
        class="copy"
        icon="copy"
        variant="quiet"
        size="sm"
        :label="t('diagnostics.copyEvent', { kind: group.event.kind, time: group.event.ts })"
        @click="copy(groupText(group))"
      />
      <EventEntry v-for="(result, index) in group.results" :key="index" class="wide" :event="result" result />
    </li>
  </ul>
</template>

<style scoped>
.events {
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
}
li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  padding: 0.4rem 0.7rem;
  border-bottom: 1px solid var(--line);
}
li:last-child {
  border-bottom: 0;
}
.copy {
  align-self: start;
}
.wide {
  grid-column: 1 / -1;
}
</style>
