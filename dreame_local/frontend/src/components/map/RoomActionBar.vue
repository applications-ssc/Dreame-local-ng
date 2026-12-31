<script setup lang="ts">
import { computed } from 'vue'
import AppButton from '@/components/base/AppButton.vue'
import AppSwitch from '@/components/base/AppSwitch.vue'
import { useRoomActions } from '@/composables/useRoomActions'
import { useText } from '@/composables/useText'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import { useRobotStore } from '@/stores/robot'

const { t, text } = useText()
const robot = useRobotStore()
const map = useMapStore()
const editor = useEditorStore()
const actions = useRoomActions()

const count = computed(() => editor.selected.length)
const isSplitting = computed(() => editor.tool === 'split')
const isLocked = computed(() => map.busy || !map.data)
const hint = computed(() => {
  if (editor.splitRoom !== null) return t('actions.hintSplit', { name: text(map.nameOf(editor.splitRoom)) })
  if (count.value === 0) return t('actions.hintNone')
  if (count.value === 1) return t('actions.hintOne')
  return count.value === 2 ? t('actions.hintTwo') : t('actions.hintMany', { n: count.value })
})
const clean = () => actions.clean(editor.selected.map((id) => text(map.nameOf(id))).join(', '))
</script>

<template>
  <div class="bar" role="toolbar" :aria-label="t('actions.toolbar')">
    <AppSwitch
      v-if="robot.state && robot.state.customized_cleaning !== null"
      class="switch"
      :model-value="robot.customizedOn"
      :label="t('param.customized')"
      :title="t(robot.cleanGeniusOn ? 'param.customizedBlockedHint' : 'param.customizedHint')"
      :disabled="robot.cleanGeniusOn"
      :commit="robot.setCustomized"
    />
    <AppButton variant="primary" icon="play" :disabled="isLocked || !count" @click="clean">{{ t('actions.clean') }}</AppButton>
    <p>{{ hint }}</p>
    <div class="group">
      <AppButton
        icon="split"
        :pressed="isSplitting"
        :disabled="isLocked || (count !== 1 && !isSplitting)"
        @click="editor.setTool(isSplitting ? null : 'split', $event.detail === 0)"
      >
        {{ t('actions.split') }}
      </AppButton>
      <AppButton icon="merge" :disabled="isLocked || count !== 2" @click="actions.merge">{{ t('actions.merge') }}</AppButton>
    </div>
  </div>
</template>

<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}
.switch {
  flex: none;
  white-space: nowrap;
}
p {
  flex: 1 1 11rem;
  min-width: 0;
  color: var(--muted);
  font-size: 0.8125rem;
  line-height: 1.35;
}
.group {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0.4rem;
  margin-left: auto;
}
</style>
