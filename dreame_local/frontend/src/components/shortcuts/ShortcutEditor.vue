<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, onMounted, useTemplateRef } from 'vue'
import AppButton from '@/components/base/AppButton.vue'
import AppSelect from '@/components/base/AppSelect.vue'
import CardBox from '@/components/base/CardBox.vue'
import FormField from '@/components/base/FormField.vue'
import SortableList from '@/components/base/SortableList.vue'
import TextInput from '@/components/base/TextInput.vue'
import ParameterChip from '@/components/rooms/ParameterChip.vue'
import { useText } from '@/composables/useText'
import { ROOM_VALUE_CHOICES } from '@/lib/rooms'
import { MAX_NAME, useShortcutsStore, type DraftRoom } from '@/stores/shortcuts'

const { t, text, label } = useText()
const shortcuts = useShortcutsStore()
const { draft } = storeToRefs(shortcuts)
const nameInput = useTemplateRef('nameInput')
onMounted(() => nameInput.value?.focus())

const nameOf = ({ id }: DraftRoom) => text(shortcuts.nameOf(id, draft.value?.mapId ?? null))
const mapOptions = computed(() => shortcuts.mapIds.map((id) => ({ value: id, label: text(shortcuts.mapNameOf(id)) })))
const choices = <T extends string>(group: string, values: T[]) =>
  values.map((value) => ({ value, label: label(group, value) }))
const suctionOptions = computed(() => choices('enum.suction', shortcuts.options.suction))
const waterOptions = computed(() => choices('enum.water', shortcuts.options.water))
const modeOptions = computed(() => choices('enum.mode', shortcuts.options.modes))
const timesOptions = computed(() =>
  ROOM_VALUE_CHOICES.times.map((n) => ({ value: n, label: t('roomParam.timesValue', { n }) })),
)
const labelFor = (param: string, room: DraftRoom) => t('roomParam.ofRoom', { param, name: nameOf(room) })
</script>

<template>
  <CardBox v-if="draft" :title="t(draft.id === null ? 'shortcuts.new' : 'shortcuts.editTitle')">
    <form @submit.prevent="shortcuts.saveDraft">
      <FormField v-slot="{ id }" :label="t('shortcuts.name', { n: MAX_NAME })">
        <TextInput :id="id" ref="nameInput" v-model="draft.name" :maxlength="MAX_NAME" />
      </FormField>
      <FormField v-if="draft.id === null && shortcuts.hasSeveralMaps" v-slot="{ id }" :label="t('shortcuts.map')">
        <AppSelect :id="id" :model-value="draft.mapId" :options="mapOptions" @update:model-value="shortcuts.setDraftMap" />
      </FormField>
      <h3>{{ t('shortcuts.rooms') }}</h3>
      <SortableList :items="draft.rooms" :name-of="nameOf" @reorder="shortcuts.reorderDraft">
        <template #default="{ item: room }">
          <div class="room" :class="{ excluded: !room.included }">
            <label class="name">
              <input v-model="room.included" type="checkbox" :aria-label="t('shortcuts.include', { name: nameOf(room) })" />
              <span class="dot" :style="{ background: shortcuts.roomOf(room.id, draft.mapId)?.color }" />
              {{ nameOf(room) }}
            </label>
            <div class="values">
              <ParameterChip v-model="room.times" :label="labelFor(t('roomParam.times'), room)" :hint="t('roomParam.timesHint')" :options="timesOptions" />
              <ParameterChip v-model="room.mode" :icons="['vac', 'mop']" :label="labelFor(t('roomParam.mode'), room)" :hint="t('roomParam.mode')" :options="modeOptions" />
              <ParameterChip v-model="room.suction" :icons="['vac']" :label="labelFor(t('roomParam.suction'), room)" :hint="t('roomParam.suction')" :options="suctionOptions" />
              <ParameterChip v-model="room.water" :icons="['mop']" :label="labelFor(t('roomParam.water'), room)" :hint="t('roomParam.waterHint')" :options="waterOptions" />
            </div>
          </div>
        </template>
      </SortableList>
      <p v-if="draft.hasExtra" class="note">{{ t('shortcuts.extraKept') }}</p>
      <div class="actions">
        <AppButton type="submit" variant="primary">{{ t('common.save') }}</AppButton>
        <AppButton @click="shortcuts.cancelEdit">{{ t('common.cancel') }}</AppButton>
      </div>
    </form>
  </CardBox>
</template>

<style scoped>
form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.6rem;
}
h3 {
  color: var(--muted);
  font-size: 0.875rem;
  font-weight: 600;
}
.room {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.3rem 1rem;
  padding: 0.4rem 0;
}
.excluded .dot,
.excluded .values {
  opacity: 0.55;
}
.name {
  display: inline-flex;
  flex: 1 1 11rem;
  align-items: center;
  gap: 0.6rem;
  min-height: 2rem;
  font-weight: 550;
  cursor: pointer;
}
.name input {
  width: 1.1rem;
  height: 1.1rem;
}
.dot {
  flex: none;
  width: 0.75rem;
  height: 0.75rem;
  border-radius: 50%;
}
.values,
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
.note {
  color: var(--muted);
  font-size: 0.85rem;
}
</style>
