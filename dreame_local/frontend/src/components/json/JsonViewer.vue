<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { JsonValue } from '@/api/types'
import AppButton from '@/components/base/AppButton.vue'
import { useCopy } from '@/composables/useCopy'
import { expandJson } from '@/lib/json'
import { useSettingsStore } from '@/stores/settings'
import JsonFormatSwitch from './JsonFormatSwitch.vue'
import JsonNode from './JsonNode.vue'

/** Zeigt ein JSON-Objekt als Baum oder unformatiert; die Wahl gilt für alle JSON-Anzeigen. */
const {
  value,
  openLevels = 1,
  toolbar = false,
} = defineProps<{
  value: JsonValue
  openLevels?: number
  /** Umschalter und Kopieren direkt am Objekt */
  toolbar?: boolean
}>()

const { t } = useI18n()
const settings = useSettingsStore()
const copy = useCopy()
const plain = computed(() => JSON.stringify(value))
</script>

<template>
  <div class="viewer">
    <div v-if="toolbar" class="toolbar">
      <JsonFormatSwitch />
      <AppButton icon="copy" variant="quiet" size="sm" :label="t('json.copy')" @click="copy(plain)" />
    </div>
    <pre v-if="settings.rawJson">{{ plain }}</pre>
    <JsonNode v-else :value="expandJson(value)" :open-levels="openLevels" />
  </div>
</template>

<style scoped>
.viewer {
  min-width: 0;
  font: 0.8125rem/1.4 var(--mono);
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: var(--font);
}
pre {
  font: inherit;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
