<script setup lang="ts">
import { computed, ref } from 'vue'
import type { JsonValue } from '@/api/types'
import DataTable, { type Column } from '@/components/base/DataTable.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import TextInput from '@/components/base/TextInput.vue'
import JsonFormatSwitch from '@/components/json/JsonFormatSwitch.vue'
import JsonViewer from '@/components/json/JsonViewer.vue'
import { useText } from '@/composables/useText'
import { expandJson, isContainer } from '@/lib/json'
import { useRobotStore } from '@/stores/robot'
import { PROPERTY_SORTS, useSettingsStore } from '@/stores/settings'

/** Zahlenwerte mit bekannter Bedeutung */
const VALUE_NAMES: Record<string, { group: string; values: (string | null)[] }> = {
  SUCTION_LEVEL: { group: 'enum.suction', values: ['quiet', 'standard', 'strong', 'turbo'] },
  WATER_VOLUME: { group: 'enum.water', values: [null, 'low', 'medium', 'high'] },
}

const { t, label } = useText()
const robot = useRobotStore()
const settings = useSettingsStore()

const nextSort = computed(
  () => PROPERTY_SORTS[(PROPERTY_SORTS.indexOf(settings.propertySort) + 1) % PROPERTY_SORTS.length]!,
)
const columns = computed<Column<'name' | 'value'>[]>(() => [
  {
    id: 'name',
    label: t('diagnostics.property'),
    header: true,
    sort: { direction: settings.propertySort, hint: t(`diagnostics.sortNext.${nextSort.value}`) },
  },
  { id: 'value', label: t('diagnostics.value') },
])
const properties = computed(() =>
  Object.entries(robot.state?.props ?? {}).map(([key, value]) => ({
    key,
    value,
    name: label('property', key, readable(key)),
    isJson: isContainer(expandJson(value)),
  })),
)

const filter = ref('')
/** Der Filter findet die Bezeichnung und den technischen Namen, z. B. „Saugstärke“ und `SUCTION_LEVEL`. */
const rows = computed(() => {
  const query = filter.value.trim().toLowerCase()
  const found = properties.value.filter(
    ({ key, name }) => name.toLowerCase().includes(query) || key.toLowerCase().includes(query),
  )
  if (settings.propertySort === 'none') return found
  const sign = settings.propertySort === 'desc' ? -1 : 1
  const collator = new Intl.Collator(settings.locale, { numeric: true, sensitivity: 'base' })
  return found.sort((a, b) => sign * collator.compare(a.name, b.name))
})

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
  <PanelHeader :title="t('diagnostics.propertiesTitle')">
    <TextInput
      v-if="!settings.rawJson"
      v-model="filter"
      class="filter"
      type="search"
      :placeholder="t('diagnostics.filter')"
      :aria-label="t('diagnostics.filter')"
    />
    <JsonFormatSwitch />
  </PanelHeader>
  <JsonViewer v-if="settings.rawJson" :value="robot.state?.props ?? {}" />
  <div v-else class="fill">
    <p v-if="filter.trim() && !rows.length" role="status">{{ t('diagnostics.noMatch') }}</p>
    <DataTable
      v-else
      class="table"
      :caption="t('diagnostics.properties')"
      :columns="columns"
      :rows="rows"
      scrolls
      @sort="settings.propertySort = nextSort"
    >
      <template #name="{ row }">{{ row.name }}</template>
      <template #value="{ row }">
        <JsonViewer v-if="row.isJson" :value="row.value" />
        <template v-else>{{ valueText(row.key, row.value) }}</template>
      </template>
    </DataTable>
  </div>
</template>

<style scoped>
.filter {
  flex: 0 1 16rem;
}
/* Füllt die Resthöhe der Seite; eine kurze Tabelle bleibt trotzdem nur so hoch wie ihre Zeilen. */
.fill {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  min-height: 16rem;
}
.table {
  min-height: 0;
}
@media (max-width: 40rem) {
  /* Auf dem Handy füllen die Bereiche darüber schon fast das Fenster. */
  .fill {
    min-height: min(24rem, 80dvh);
  }
  .filter {
    flex: 1 1 100%;
    order: 1;
  }
}
</style>
