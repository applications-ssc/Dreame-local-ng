<script setup lang="ts">
import { computed } from 'vue'
import type { JsonValue } from '@/api/types'
import DataTable, { type Column } from '@/components/base/DataTable.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import JsonFormatSwitch from '@/components/json/JsonFormatSwitch.vue'
import JsonViewer from '@/components/json/JsonViewer.vue'
import { useText } from '@/composables/useText'
import { expandJson, isContainer } from '@/lib/json'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'

/** Zahlenwerte mit bekannter Bedeutung */
const VALUE_NAMES: Record<string, { group: string; values: (string | null)[] }> = {
  SUCTION_LEVEL: { group: 'enum.suction', values: ['quiet', 'standard', 'strong', 'turbo'] },
  WATER_VOLUME: { group: 'enum.water', values: [null, 'low', 'medium', 'high'] },
}

const { t, label } = useText()
const robot = useRobotStore()
const settings = useSettingsStore()

const columns = computed<Column<'name' | 'value'>[]>(() => [
  { id: 'name', label: t('diagnostics.property'), header: true },
  { id: 'value', label: t('diagnostics.value') },
])
const rows = computed(() =>
  Object.entries(robot.state?.props ?? {}).map(([key, value]) => ({
    key,
    value,
    name: label('property', key, readable(key)),
    isJson: isContainer(expandJson(value)),
  })),
)

function readable(key: string) {
  const text = key.toLowerCase().replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}
function valueName(key: string, value: JsonValue) {
  if (key === 'STATE') return robot.state?.state === 'UNKNOWN' ? null : label('enum.state', robot.state?.state)
  const known = VALUE_NAMES[key]
  const name = known?.values[Number(value)]
  return known && name ? label(known.group, name) : null
}
function valueText(key: string, value: JsonValue) {
  if (value === null || value === '') return '–'
  const name = valueName(key, value)
  return name ? t('diagnostics.valueLabel', { value: String(value), label: name }) : String(value)
}
</script>

<template>
  <PanelHeader :title="t('diagnostics.propertiesTitle')"><JsonFormatSwitch /></PanelHeader>
  <JsonViewer v-if="settings.rawJson" :value="robot.state?.props ?? {}" />
  <DataTable v-else :caption="t('diagnostics.properties')" :columns="columns" :rows="rows">
    <template #name="{ row }">{{ row.name }}</template>
    <template #value="{ row }">
      <JsonViewer v-if="row.isJson" :value="row.value" />
      <template v-else>{{ valueText(row.key, row.value) }}</template>
    </template>
  </DataTable>
</template>
