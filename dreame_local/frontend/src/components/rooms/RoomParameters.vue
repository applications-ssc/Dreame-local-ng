<script setup lang="ts">
import { computed } from 'vue'
import type { Room, RoomValueKey } from '@/api/types'
import NumberInput from '@/components/base/NumberInput.vue'
import { useRoomActions } from '@/composables/useRoomActions'
import { useText } from '@/composables/useText'
import { FLOORS, floorValue, MOPPING_ONLY, ROOM_VALUE_CHOICES, WETNESS, wetnessBand } from '@/lib/rooms'
import { msg } from '@/lib/text'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'
import ParameterChip from './ParameterChip.vue'

const { room, name } = defineProps<{ room: Room; name: string }>()

const VALUE_ICONS: Record<RoomValueKey, string[]> = {
  times: [], mode: ['vac', 'mop'], suction: ['vac'], wetness: ['mop'], route: ['mop'],
}

const { t, label } = useText()
const robot = useRobotStore()
const map = useMapStore()
const actions = useRoomActions()

const labelFor = (param: string) => t('roomParam.ofRoom', { param, name })

// ---- Raumtyp und Bodenart: Eigenschaften der Karte
const types = computed(() =>
  Object.entries(map.data?.room_types ?? {}).map(([id, fallback]) => ({
    value: Number(id),
    label: label('enum.roomType', id, fallback),
  })),
)
const type = computed(() => {
  const value = room.attrs.type
  const isKnown = types.value.some((option) => option.value === value)
  return {
    value: isKnown ? value : null,
    icon: `rt-${isKnown ? value : 0}`,
    placeholder: isKnown || value == null ? undefined : t('roomParam.unknownCode', { code: value }),
  }
})
const setType = (value: number) => actions.setType(room, value, label('enum.roomType', value, map.data?.room_types[value]))

const floors = computed(() => FLOORS.map((value) => ({ value, label: label('enum.floor', value) })))
const setFloor = (value: string) => actions.setFloor(room, value)

// ---- Raumwerte der Individuellen Reinigung
const hasValues = computed(() => Array.isArray(room.attrs.cleanset))
const choiceLabel = {
  times: (n: number) => t('roomParam.timesValue', { n }),
  mode: (value: number) => label('enum.roomMode', value),
  suction: String,
  route: (value: number) => label('enum.route', value),
}
const values = computed(() =>
  (['times', 'mode', 'suction', 'wetness', 'route'] as const).map((key) => {
    const paramHint = t(`roomParam.${key}Hint`)
    return {
      key,
      icons: VALUE_ICONS[key],
      label: labelFor(t(`roomParam.${key}`)),
      hint: robot.customizedOn ? paramHint : t('roomParam.onlyCustomized', { hint: paramHint }),
      value: map.valueOf(room, key),
      inactive: !robot.customizedOn || (key === 'route' && map.valueOf(room, 'mode') !== MOPPING_ONLY),
      options:
        key === 'wetness'
          ? []
          : ROOM_VALUE_CHOICES[key].map((value) => ({ value, label: choiceLabel[key](value) })),
      commit: (value: number) =>
        map.setValue(room, key, value, msg('roomParam.ofRoom', { param: msg(`roomParam.${key}`), name })),
    }
  }),
)
const wetnessName = (value: number | null) => (value === null ? undefined : label('enum.water', wetnessBand(value)))
</script>

<template>
  <div class="parameters">
    <ParameterChip
      :icons="[type.icon]"
      :label="labelFor(t('roomParam.type'))"
      :hint="t('roomParam.typeHint')"
      :model-value="type.value"
      :options="types"
      :placeholder="type.placeholder"
      :disabled="map.busy"
      :commit="setType"
      unverified
    />
    <ParameterChip
      :label="labelFor(t('roomParam.floor'))"
      :hint="t('roomParam.floorHint')"
      :model-value="floorValue(room.attrs)"
      :options="floors"
      :placeholder="t('roomParam.floor')"
      :disabled="map.busy"
      :commit="setFloor"
    />
    <template v-if="hasValues">
      <ParameterChip
        v-for="entry in values"
        :key="entry.key"
        :icons="entry.icons"
        :label="entry.label"
        :hint="entry.hint"
        :model-value="entry.value"
        :options="entry.options"
        :inactive="entry.inactive"
        :commit="entry.commit"
      >
        <template v-if="entry.key === 'wetness'" #default>
          <NumberInput
            class="number"
            v-bind="WETNESS"
            :model-value="entry.value"
            :disabled="entry.inactive"
            :aria-label="entry.label"
            :title="wetnessName(entry.value)"
            :commit="entry.commit"
          />
        </template>
      </ParameterChip>
    </template>
  </div>
</template>

<style scoped>
.parameters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.3rem 0.4rem;
  min-width: 0;
  padding: 0 0.35rem 0.5rem;
}
.number {
  width: 3.2rem;
  padding: 0.12rem 0.2rem;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  font-weight: 650;
  text-align: center;
}
</style>
