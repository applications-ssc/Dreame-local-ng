<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/base/AppIcon.vue'
import AppSelect, { type SelectOption } from '@/components/base/AppSelect.vue'
import { msg } from '@/lib/text'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useSettingsStore } from '@/stores/settings'

/** Wechselt zwischen gespeicherten Karten und der Live Karte. */
const LIVE = 'live'

const { t } = useI18n()
const settings = useSettingsStore()
const map = useMapStore()
const editor = useEditorStore()

function titleOf(id: number) {
  const { maps, map_id, view, width, height } = map.data!
  const name = maps.items.find((item) => item.id === id)?.name || t('map.unnamed')
  const title = view !== LIVE && map_id === id ? t('map.itemSize', { id, name, width, height }) : t('map.item', { id, name })
  return id === maps.current ? t('map.itemActive', { title }) : title
}
const options = computed<SelectOption<number | typeof LIVE>[]>(() => {
  if (!map.data) return []
  const { live, maps } = map.data
  const saved = maps.ids.map((id) => ({ value: id, label: titleOf(id) }))
  if (!live.available) return saved
  const title = live.curid == null ? t('map.live') : t('map.liveId', { id: live.curid })
  return [...saved, { value: LIVE, label: live.complete === 0 ? t('map.liveIncomplete', { title }) : title }]
})

/** Gewählte Karte, bis der Roboter den Wechsel bestätigt */
const requested = ref<number | null>(null)
const current = computed(() => {
  if (map.isLive) return LIVE
  return (map.pending && requested.value) || map.savedMapId
})
const title = computed(() => {
  if (!map.data) return undefined
  const { map_id: id, width, height } = map.data
  return map.isLive ? t('map.liveTitle', { id, width, height }) : titleOf(id)
})

async function choose(value: number | typeof LIVE) {
  if (value === LIVE || map.isLive) {
    // Nur die Ansicht wechselt; ein Befehl ist erst nötig, wenn die Karte nicht aktiv ist.
    settings.mapView = value === LIVE ? 'live' : 'saved'
    await editor.reload()
  }
  if (value === LIVE || value === map.savedMapId) return
  requested.value = value
  await map.run({ action: 'select_map', map_id: value }, msg('job.selectMap'))
}
</script>

<template>
  <div class="map-select" role="group" :aria-label="t('map.active')" :title="title">
    <AppIcon name="map" />
    <AppSelect
      class="select"
      :model-value="current"
      :options="options"
      :placeholder="t('map.noList')"
      :aria-label="t('map.switch')"
      :commit="choose"
    />
  </div>
</template>

<style scoped>
.map-select {
  display: inline-flex;
  flex: 0 1 auto;
  align-items: center;
  gap: 0.4rem;
  min-width: 0;
  max-width: min(22rem, 100%);
  padding-left: 0.8rem;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface-2);
}
.map-select:focus-within {
  outline: 2px solid var(--focus);
  outline-offset: 2px;
}
.select {
  flex: 1 1 auto;
  width: auto;
  min-width: 0;
  min-height: 2.125rem;
  padding: 0.25rem 0.8rem 0.25rem 0;
  border: 0;
  background: transparent;
  font-size: 0.9375rem;
  font-weight: 650;
  text-overflow: ellipsis;
  cursor: pointer;
}
.select:focus-visible {
  outline: none;
}
.select :deep(option) {
  background: var(--surface);
}
</style>
