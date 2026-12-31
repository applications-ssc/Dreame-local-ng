<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { Room } from '@/api/types'
import AppButton from '@/components/base/AppButton.vue'
import { useRoomActions } from '@/composables/useRoomActions'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import RoomParameters from './RoomParameters.vue'

defineProps<{
  room: Room
  name: string
  /** Rang in der Reinigungsreihenfolge */
  rank?: number
}>()

const { t } = useI18n()
const map = useMapStore()
const editor = useEditorStore()
const actions = useRoomActions()
</script>

<template>
  <div class="item">
    <div class="head">
      <button
        type="button"
        class="select"
        :class="{ hidden: room.hidden }"
        :aria-pressed="editor.selected.includes(room.id)"
        :title="room.hidden ? t('rooms.isHidden') : undefined"
        @click="editor.toggle(room.id)"
      >
        <span class="dot" :style="{ background: room.color }" />
        <span class="name"><span v-if="rank" class="rank" :title="t('rooms.position')">{{ rank }}.</span>{{ name }}</span>
        <span class="id">#{{ room.id }}</span>
      </button>
      <AppButton
        size="sm"
        variant="quiet"
        :icon="room.hidden ? 'eye' : 'eye-off'"
        :label="t(room.hidden ? 'rooms.showRoom' : 'rooms.hideRoom', { name })"
        :disabled="map.busy"
        @click="actions.setHidden(room, !room.hidden)"
      />
      <AppButton
        size="sm"
        variant="quiet"
        icon="edit"
        :label="t('rooms.renameRoom', { name })"
        :disabled="map.busy"
        @click="actions.rename(room.id, name)"
      />
    </div>
    <RoomParameters :room="room" :name="name" />
  </div>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: 0.15rem;
}
.select {
  display: grid;
  flex: 1 1 9rem;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 0.6rem;
  min-width: 0;
  min-height: 2.75rem;
  padding: 0.35rem;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.12s;
}
.select:hover {
  background: var(--surface-2);
}
.select[aria-pressed='true'] {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-ink);
}
.hidden {
  opacity: 0.55;
  text-decoration: line-through;
}
.dot {
  width: 0.8rem;
  height: 0.8rem;
  border-radius: 50%;
}
.name {
  font-weight: 550;
  overflow-wrap: anywhere;
}
.rank {
  display: inline-block;
  min-width: 1.4em;
  margin-right: 0.15rem;
  color: var(--muted);
  font-weight: 700;
}
.id {
  color: var(--muted);
  font-size: 0.8125rem;
}
[aria-pressed='true'] .rank {
  color: inherit;
}
</style>
