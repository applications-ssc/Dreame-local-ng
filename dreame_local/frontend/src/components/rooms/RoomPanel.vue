<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Room } from '@/api/types'
import AppButton from '@/components/base/AppButton.vue'
import AppSelect from '@/components/base/AppSelect.vue'
import FormField from '@/components/base/FormField.vue'
import PanelHeader from '@/components/base/PanelHeader.vue'
import SortableList from '@/components/base/SortableList.vue'
import TextInput from '@/components/base/TextInput.vue'
import { useText } from '@/composables/useText'
import { canOrder, moveInOrder, orderedIds, orderRanks, SORT_KEYS, sortRooms } from '@/lib/rooms'
import { useEditorStore } from '@/stores/editor'
import { roomLabel, useMapStore } from '@/stores/map'
import { useSettingsStore } from '@/stores/settings'
import RoomItem from './RoomItem.vue'

const SEARCH_FROM = 13

const { t, text } = useText()
const settings = useSettingsStore()
const map = useMapStore()
const editor = useEditorStore()

const nameOf = (room: Room) => text(roomLabel(room))
const sortOptions = computed(() => SORT_KEYS.map((value) => ({ value, label: t(`enum.sort.${value}`) })))
const ranks = computed(() => orderRanks(map.rooms, map.orderOf))

const hasSearch = computed(() => map.visibleRooms.length >= SEARCH_FROM)
const search = ref('')
const rooms = computed(() => {
  const sorted = sortRooms(map.visibleRooms, settings.roomSort, settings.sortDirection, map.orderOf, nameOf)
  const query = hasSearch.value ? search.value.trim().toLowerCase() : ''
  return query
    ? sorted.filter((room) => nameOf(room).toLowerCase().includes(query) || `#${room.id}`.includes(query))
    : sorted
})
const isSortable = computed(() => settings.roomSort === 'order' && settings.sortDirection === 'asc')

const selectAll = () => editor.select(rooms.value.filter((room) => !room.hidden).map((room) => room.id))
const reorder = (visible: number[], moved: number) =>
  map.setOrder(moveInOrder(orderedIds(map.rooms, map.orderOf), visible, moved))
</script>

<template>
  <div class="tools">
    <PanelHeader :title="t('rooms.title')" :count="map.visibleRooms.length">
      <AppButton
        v-if="map.hiddenCount"
        size="sm"
        :icon="settings.showHiddenRooms ? 'eye-off' : 'eye'"
        :label="t(settings.showHiddenRooms ? 'rooms.hide' : 'rooms.show', { n: map.hiddenCount })"
        @click="settings.showHiddenRooms = !settings.showHiddenRooms"
      >
        {{ map.hiddenCount }}
      </AppButton>
      <AppButton size="sm" @click="selectAll">{{ t('rooms.all') }}</AppButton>
      <AppButton size="sm" @click="editor.select([])">{{ t('rooms.none') }}</AppButton>
    </PanelHeader>
    <FormField v-if="map.visibleRooms.length > 1" v-slot="{ id }" :label="t('rooms.sortBy')" inline>
      <AppSelect :id="id" v-model="settings.roomSort" :options="sortOptions" />
      <AppButton
        size="sm"
        variant="quiet"
        :icon="settings.sortDirection === 'asc' ? 'sort-asc' : 'sort-desc'"
        :label="t(settings.sortDirection === 'asc' ? 'rooms.ascending' : 'rooms.descending')"
        @click="settings.toggleSortDirection"
      />
    </FormField>
    <TextInput v-if="hasSearch" v-model="search" type="search" :placeholder="t('rooms.search')" :aria-label="t('rooms.search')" />
  </div>
  <SortableList class="list" :items="rooms" :name-of="nameOf" :enabled="isSortable" :can-move="canOrder" @reorder="reorder">
    <template #default="{ item }">
      <RoomItem :room="item" :name="nameOf(item)" :rank="ranks.get(item.id)" />
    </template>
  </SortableList>
  <p v-if="map.status !== 'loading' && !map.visibleRooms.length" class="empty">{{ t('rooms.empty') }}</p>
</template>

<style scoped>
.tools {
  display: grid;
  gap: 0.75rem;
}
.empty {
  color: var(--muted);
}
@media (min-width: 60rem) {
  /* Nur die Liste scrollt, Sortierung und Suche bleiben stehen. */
  .tools {
    position: sticky;
    top: 0;
    z-index: 1;
    padding-bottom: 0.5rem;
    background: var(--bg);
  }
}
</style>
