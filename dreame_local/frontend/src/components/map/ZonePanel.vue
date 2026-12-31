<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import { useRoomActions } from '@/composables/useRoomActions'
import { ZONE_KINDS } from '@/lib/zonedraw'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import ZoneSwatch from './ZoneSwatch.vue'

const { t } = useI18n()
const map = useMapStore()
const editor = useEditorStore()
const actions = useRoomActions()

const toolHint = computed(() => {
  const isOpen = editor.phase === 'armed' || editor.phase === 'armedDown'
  if (editor.zoneTool === 'wall') return t(isOpen ? 'zones.drawWallNext' : 'zones.drawWall')
  return t(isOpen ? 'zones.drawAreaNext' : 'zones.drawArea')
})
const listHint = computed(() => {
  if (editor.editing) return t('zones.hintEdit')
  return t(editor.dirty ? 'zones.hintDirty' : 'zones.hintClean')
})
const zones = computed(() =>
  ZONE_KINDS.flatMap((kind) =>
    editor.zones[kind].map((_, index) => {
      const name = t('zones.numbered', { kind: t(`enum.zone.${kind}`), n: index + 1 })
      return {
        kind,
        index,
        name,
        text: kind === 'clean' ? t('zones.onlyNow', { zone: name }) : name,
        editing: editor.isEditing(kind, index),
      }
    }),
  ),
)
const cleanLabel = computed(() => {
  const n = editor.zones.clean.length
  return n ? t('zones.cleanCount', { n }) : t('zones.clean')
})
</script>

<template>
  <div class="tools" role="group" :aria-label="t('zones.kind')">
    <AppButton
      v-for="kind in ZONE_KINDS"
      :key="kind"
      class="tool"
      :pressed="editor.zoneTool === kind"
      :disabled="!map.data"
      @click="editor.setTool(editor.zoneTool === kind ? null : kind, $event.detail === 0)"
    >
      <ZoneSwatch :kind="kind" />{{ t(`enum.zone.${kind}`) }}
    </AppButton>
  </div>
  <p class="hint" aria-live="polite">
    <template v-if="editor.zoneTool"><strong>{{ t(`enum.zone.${editor.zoneTool}`) }}</strong><br />{{ toolHint }}</template>
    <template v-else>{{ listHint }}</template>
  </p>
  <div>
    <PanelHeader :title="t('zones.list')" />
    <p v-if="!zones.length" class="hint">{{ t('zones.empty') }}</p>
    <ul>
      <li v-for="zone in zones" :key="`${zone.kind}${zone.index}`">
        <ZoneSwatch :kind="zone.kind" />
        <span class="name">{{ zone.text }}</span>
        <AppButton
          size="sm"
          :variant="zone.editing ? 'primary' : 'quiet'"
          :icon="zone.editing ? 'check' : 'edit'"
          :pressed="zone.editing"
          :label="t(zone.editing ? 'zones.finish' : 'zones.edit', { zone: zone.name })"
          @click="editor.toggleEditing(zone)"
        />
        <AppButton size="sm" variant="quiet" icon="trash" :label="t('zones.remove', { zone: zone.name })" @click="editor.deleteZone(zone)" />
      </li>
    </ul>
  </div>
  <div class="stack">
    <AppButton :variant="editor.dirty ? 'primary' : 'default'" :disabled="map.busy || !map.data" @click="actions.saveZones">
      {{ t('zones.save') }}
    </AppButton>
    <AppButton :disabled="map.busy || !editor.zones.clean.length" @click="actions.cleanZones">{{ cleanLabel }}</AppButton>
    <AppButton variant="quiet-danger" icon="trash" :disabled="map.busy || !editor.zoneCount" @click="actions.clearZones">
      {{ t('zones.clear') }}
    </AppButton>
  </div>
</template>

<style scoped>
.tools {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.4rem;
}
.tool {
  justify-content: flex-start;
}
.hint {
  color: var(--muted);
  font-size: 0.9375rem;
  text-wrap: pretty;
}
li {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  min-height: 2.5rem;
  border-bottom: 1px solid var(--line);
}
li:last-child {
  border-bottom: 0;
}
.name {
  flex: 1;
}
.stack {
  display: grid;
  gap: 0.5rem;
}
</style>
