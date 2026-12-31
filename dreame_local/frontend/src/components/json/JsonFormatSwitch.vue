<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppSwitch from '@/components/base/AppSwitch.vue'
import { useSettingsStore } from '@/stores/settings'

/** Formatiert oder unformatiert; gilt für alle JSON-Anzeigen. */
const { t } = useI18n()
const settings = useSettingsStore()
</script>

<template>
  <AppSwitch v-model="settings.rawJson" :label="t('json.unformatted')" />
</template>
