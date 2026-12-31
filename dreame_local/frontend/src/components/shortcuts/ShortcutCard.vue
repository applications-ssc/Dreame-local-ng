<script setup lang="ts">
import { computed } from 'vue'
import { ApiError } from '@/api'
import type { Shortcut } from '@/api/types'
import AppButton from '@/components/base/AppButton.vue'
import CardBox from '@/components/base/CardBox.vue'
import { useText } from '@/composables/useText'
import { reasonOf } from '@/i18n/reason'
import { msg, type Text } from '@/lib/text'
import { useShortcutsStore } from '@/stores/shortcuts'
import { useUiStore } from '@/stores/ui'

const { shortcut } = defineProps<{ shortcut: Shortcut }>()

const { t, text } = useText()
const ui = useUiStore()
const shortcuts = useShortcutsStore()

const name = computed(() => shortcut.name || t('shortcuts.unnamed'))
const mapId = computed(() => shortcuts.mapOf(shortcut))
const roomNames = computed(() => shortcut.rooms.map((room) => text(shortcuts.nameOf(room.id, mapId.value))))
const content = computed(() => {
  if (shortcut.detail_problem) {
    return t('shortcuts.detailError', { reason: text(reasonOf(ApiError.from(shortcut.detail_problem))) })
  }
  const rooms = roomNames.value.join(' → ') || t('shortcuts.noRooms')
  return shortcut.stages > 1 ? t('shortcuts.stages', { rooms, n: shortcut.stages }) : rooms
})

async function start() {
  const body: Text[] = [roomNames.value.join(', ')]
  if (mapId.value !== null && mapId.value !== shortcuts.currentMap) {
    body.push(msg('shortcuts.startOtherMap', { map: shortcuts.mapNameOf(mapId.value) }))
  }
  const confirmed = await ui.confirm({
    title: msg('shortcuts.startTitle', { name: name.value }),
    body,
    confirm: msg('dialog.startCleaning'),
  })
  if (confirmed) await shortcuts.start(shortcut.id)
}
async function rename() {
  const next = await ui.prompt({
    title: msg('shortcuts.renameTitle'),
    input: { label: msg('shortcuts.renameLabel'), value: shortcut.name },
    confirm: msg('common.rename'),
  })
  if (next) await shortcuts.rename(shortcut.id, next)
}
async function remove() {
  const confirmed = await ui.confirm({
    title: msg('shortcuts.deleteTitle', { name: name.value }),
    body: [msg('shortcuts.deleteBody')],
    confirm: msg('common.delete'),
    danger: true,
  })
  if (confirmed) await shortcuts.remove(shortcut.id)
}
</script>

<template>
  <CardBox class="shortcut">
    <p class="head">
      <b>{{ name }}</b> <small>#{{ shortcut.id }}</small>
      <small v-if="shortcuts.hasSeveralMaps && mapId !== null">{{ text(shortcuts.mapNameOf(mapId)) }}</small>
    </p>
    <p class="rooms">{{ content }}</p>
    <div class="actions">
      <AppButton @click="start">{{ t('shortcuts.start') }}</AppButton>
      <AppButton
        :disabled="!shortcut.editable"
        :title="shortcut.editable ? undefined : t('shortcuts.notEditable')"
        @click="shortcuts.edit(shortcut)"
      >
        {{ t('common.edit') }}
      </AppButton>
      <AppButton
        :disabled="!shortcut.editable || !shortcut.rooms.length"
        :title="shortcut.editable ? undefined : t('shortcuts.notCopyable')"
        @click="shortcuts.duplicate(shortcut)"
      >
        {{ t('shortcuts.duplicate') }}
      </AppButton>
      <AppButton @click="rename">{{ t('common.rename') }}</AppButton>
      <AppButton variant="danger" @click="remove">{{ t('common.delete') }}</AppButton>
    </div>
  </CardBox>
</template>

<style scoped>
.shortcut {
  display: grid;
  gap: 0.5rem;
}
small {
  margin-left: 0.5rem;
}
small,
.rooms {
  color: var(--muted);
}
.rooms {
  font-size: 0.875rem;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
</style>
