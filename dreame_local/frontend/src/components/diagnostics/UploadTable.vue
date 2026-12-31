<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import DataTable, { type Column } from '@/components/base/DataTable.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import { useDiagnosticsStore } from '@/stores/diagnostics'

const KB = 1024
const MB = KB * KB

const { t, d } = useI18n()
const diagnostics = useDiagnosticsStore()
const columns = computed<Column<'path' | 'size' | 'date'>[]>(() => [
  { id: 'path', label: t('diagnostics.path'), mono: true },
  { id: 'size', label: t('diagnostics.size'), numeric: true },
  { id: 'date', label: t('diagnostics.date') },
])
const rows = computed(() =>
  diagnostics.uploads.map((upload, index) => ({ key: `${upload.name} ${upload.mtime} ${index}`, ...upload })),
)
const sizeText = (bytes: number) =>
  bytes >= MB
    ? t('diagnostics.megabytes', { n: (bytes / MB).toFixed(1) })
    : t('diagnostics.kilobytes', { n: (bytes / KB).toFixed(1) })
</script>

<template>
  <PanelHeader :title="t('diagnostics.uploads')" />
  <p v-if="!rows.length">{{ t('diagnostics.noUploads') }}</p>
  <DataTable v-else :caption="t('diagnostics.uploads')" :columns="columns" :rows="rows">
    <template #path="{ row }">{{ row.name }}</template>
    <template #size="{ row }">{{ sizeText(row.size) }}</template>
    <template #date="{ row }">{{ d(new Date(row.mtime * 1000), 'dateTime') }}</template>
  </DataTable>
</template>
