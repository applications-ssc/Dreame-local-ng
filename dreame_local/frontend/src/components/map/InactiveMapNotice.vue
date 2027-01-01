<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AlertBox from '@/components/base/AlertBox.vue'
import AppButton from '@/components/base/AppButton.vue'
import { msg } from '@/lib/text'
import { mapLabel, useMapStore } from '@/stores/map'
import { useUiStore } from '@/stores/ui'

/** Hinweis, dass der Roboter auf einer anderen als der angezeigten Karte arbeitet, mit dem Befehl zum Aktivieren */
const { t } = useI18n()
const ui = useUiStore()
const map = useMapStore()

async function activate() {
  const id = map.mapId
  if (id === null) return
  const confirmed = await ui.confirm({
    title: msg('dialog.activateMapTitle', { name: mapLabel(map.data?.maps.items ?? [], id) }),
    body: [msg('dialog.activateMapBody')],
    confirm: msg('dialog.activateMapConfirm'),
  })
  if (confirmed) await map.run({ action: 'select_map', map_id: id }, msg('job.selectMap'))
}
</script>

<template>
  <AlertBox v-if="map.isInactive" kind="warn" :title="t('map.inactive')">
    <p>{{ t('map.inactiveHint') }}</p>
    <AppButton class="activate" size="sm" :disabled="map.busy || map.pending !== null" @click="activate">
      {{ t('map.activate') }}
    </AppButton>
  </AlertBox>
</template>

<style scoped>
.activate {
  margin-top: 0.5rem;
}
</style>
