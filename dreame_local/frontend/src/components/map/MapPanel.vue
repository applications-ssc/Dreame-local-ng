<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import AppIcon from '@/components/base/AppIcon.vue'
import { angleOf, ROTATIONS } from '@/lib/rooms'
import { msg } from '@/lib/text'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useUiStore } from '@/stores/ui'

const { t } = useI18n()
const ui = useUiStore()
const map = useMapStore()
const editor = useEditorStore()

const angle = computed(() => angleOf(map.data?.maps.items ?? [], map.savedMapId))
const isLocked = computed(() => map.busy || map.pending !== null || map.savedMapId === null)

async function fastMap() {
  const confirmed = await ui.confirm({
    title: msg('dialog.fastMapTitle'),
    body: [msg('dialog.fastMapBody')],
    confirm: msg('dialog.fastMapConfirm'),
  })
  if (confirmed) await map.run({ action: 'fast_map' }, msg('job.fastMap'))
}
async function reload() {
  const confirmed =
    !editor.dirty ||
    (await ui.confirm({
      title: msg('dialog.discardTitle'),
      body: [msg('dialog.discardBody')],
      confirm: msg('dialog.discardConfirm'),
      danger: true,
    }))
  if (confirmed) await editor.reload()
}
async function save() {
  const confirmed = await ui.confirm({
    title: msg('dialog.saveMapTitle'),
    body: [msg('dialog.saveMapBody')],
    confirm: msg('common.save'),
  })
  if (confirmed) await map.run({ action: 'save_map' }, msg('job.saveMap'))
}
const backup = () => map.run({ action: 'backup_map' }, msg('job.backup'))

async function rotate(next: number) {
  const id = map.savedMapId
  if (id === null) return
  const confirmed = await ui.confirm({
    title: msg('dialog.rotateTitle', { id, angle: next }),
    body: [msg('dialog.rotateBody', { angle: next })],
    confirm: msg('dialog.rotateConfirm'),
  })
  if (confirmed) await map.run({ action: 'rotate_map', map_id: id, angle: next }, msg('job.rotateMap'))
}
async function rename() {
  const id = map.savedMapId
  if (id === null) return
  const name = await ui.prompt({
    title: msg('dialog.renameMapTitle', { id }),
    input: { label: msg('dialog.renameMapLabel'), value: '' },
    confirm: msg('common.rename'),
  })
  if (name) await map.run({ action: 'rename_map', map_id: id, name }, msg('job.renameMap'))
}

const options = computed(() => [
  { id: 'fastMap', label: t('mapPanel.fastMap'), hint: t('mapPanel.fastMapHint'), run: fastMap },
  { id: 'reload', icon: 'refresh', label: t('mapPanel.reload'), hint: t('mapPanel.reloadHint'), run: reload },
  { id: 'request', icon: 'map', label: t('map.request'), hint: t('mapPanel.requestHint'), run: map.requestMap },
  { id: 'save', label: t('mapPanel.save'), hint: t('mapPanel.saveHint'), run: save },
  { id: 'backup', label: t('mapPanel.backup'), hint: t('mapPanel.backupHint'), run: backup },
])
</script>

<template>
  <div v-for="option in options" :key="option.id" class="option">
    <AppButton :icon="option.icon" :disabled="map.busy" @click="option.run">{{ option.label }}</AppButton>
    <p>{{ option.hint }}</p>
  </div>
  <div class="option" role="group" :aria-label="t('mapPanel.rotate')">
    <span>{{ t('mapPanel.rotate') }}</span>
    <div class="angles">
      <AppButton
        v-for="value in ROTATIONS"
        :key="value"
        size="sm"
        :pressed="angle === value"
        :disabled="isLocked"
        :label="t('mapPanel.rotateTo', { angle: value })"
        @click="rotate(value)"
      >
        <AppIcon name="rot" :style="{ transform: `rotate(${-value}deg)` }" />{{ t('mapPanel.angle', { angle: value }) }}
      </AppButton>
    </div>
  </div>
  <div class="option">
    <AppButton :disabled="map.busy || map.savedMapId === null" @click="rename">{{ t('mapPanel.rename') }}</AppButton>
  </div>
</template>

<style scoped>
.option {
  display: grid;
  gap: 0.25rem;
}
p {
  color: var(--muted);
  font-size: 0.8125rem;
}
.angles {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
</style>
