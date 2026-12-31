<script setup lang="ts">
import { computed } from 'vue'
import AppSelect from '@/components/base/AppSelect.vue'
import AppSwitch from '@/components/base/AppSwitch.vue'
import CardBox from '@/components/base/CardBox.vue'
import FormField from '@/components/base/FormField.vue'
import { useText } from '@/composables/useText'
import { wetnessBand } from '@/lib/rooms'
import { dynamicKey, msg, type Text } from '@/lib/text'
import { useRobotStore } from '@/stores/robot'
import WetnessSlider from './WetnessSlider.vue'

const { t, label } = useText()
const robot = useRobotStore()
const state = computed(() => robot.state)

/** Auswahlfelder; bei CleanGenius ersetzt dessen Modus die einzelnen Werte. */
const selects = computed(() => {
  const s = state.value
  if (!s) return []
  const manual = !robot.cleanGeniusOn
  return [
    { id: 'cleangenius', property: 'CLEANGENIUS', value: s.cleangenius, values: ['off', 'routine_cleaning', 'deep_cleaning'], shown: s.cleangenius_available },
    { id: 'cleangeniusMode', property: 'CLEANGENIUS_MODE', value: s.cleangenius_mode, values: ['vacuum_and_mop', 'mop_after_vacuum'], shown: s.cleangenius_available && !manual },
    { id: 'suction', property: 'SUCTION_LEVEL', value: s.suction, values: ['quiet', 'standard', 'strong', 'turbo'], shown: manual, perRoom: true },
    { id: 'water', property: 'WATER_VOLUME', value: s.water, values: ['low', 'medium', 'high'], shown: manual && s.wetness === null, perRoom: true },
    { id: 'mode', property: 'CLEANING_MODE', value: s.mode, values: s.mode_options, shown: manual, perRoom: true },
  ]
    .filter((field) => field.shown)
    .map((field) => ({
      ...field,
      label: t(dynamicKey('param', field.id)),
      disabled: Boolean(field.perRoom) && robot.customizedOn,
      options: field.values.map((value) => ({ value, label: label(`enum.${field.id}`, value) })),
      commit: (value: string) =>
        send(field.property, value, msg(dynamicKey('param', field.id)), msg(dynamicKey(`enum.${field.id}`, value))),
    }))
})
const customizedText = computed(() => {
  if (robot.cleanGeniusOn) return t('param.customizedBlocked')
  return t(robot.customizedOn ? 'param.customizedOn' : 'common.off')
})

const send = (property: string, value: string | number, name: Text, valueName: Text) =>
  robot.command({ set: property, value }, msg('common.labelValue', { label: name, value: valueName }))
const setWetness = (value: number) =>
  send(
    'WETNESS_LEVEL',
    value,
    msg('param.water'),
    msg('param.wetnessValue', { value, label: msg(`enum.water.${wetnessBand(value)}`) }),
  )
</script>

<template>
  <CardBox :title="t('param.title')">
    <div v-if="state" class="parameters">
      <FormField v-if="state.customized_cleaning !== null" :label="t('param.customized')">
        <template #default="{ id }">
          <AppSwitch
            :id="id"
            :model-value="robot.customizedOn"
            :label="customizedText"
            :disabled="robot.cleanGeniusOn"
            :commit="robot.setCustomized"
          />
        </template>
      </FormField>
      <FormField v-for="field in selects" :key="field.id" v-slot="{ id }" :label="field.label" :class="{ off: field.disabled }">
        <AppSelect :id="id" class="select" :model-value="field.value" :options="field.options" :disabled="field.disabled" :commit="field.commit" />
      </FormField>
      <FormField
        v-if="state.wetness !== null && !robot.cleanGeniusOn"
        v-slot="{ id, describedBy }"
        :label="t('param.water')"
        :hint="t('param.wetnessHint')"
        :class="{ off: robot.customizedOn }"
      >
        <WetnessSlider
          :id="id"
          :model-value="state.wetness"
          :label="t('param.water')"
          :aria-describedby="describedBy"
          :disabled="robot.customizedOn"
          :commit="setWetness"
        />
      </FormField>
    </div>
  </CardBox>
</template>

<style scoped>
.parameters {
  display: flex;
  flex-wrap: wrap;
  align-items: start;
  gap: 0.9rem 1.1rem;
}
.select {
  width: auto;
  max-width: 100%;
}
.off {
  opacity: 0.55;
}
</style>
