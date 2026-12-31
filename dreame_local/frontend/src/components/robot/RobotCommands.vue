<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import { msg } from '@/lib/text'
import { useRobotStore } from '@/stores/robot'

defineProps<{ size?: 'md' | 'sm' }>()
const emit = defineEmits<{ sent: [] }>()

const COMMANDS = [
  { action: 'start', icon: 'play', variant: 'primary' },
  { action: 'pause', icon: 'pause', variant: 'default' },
  { action: 'return_to_base', icon: 'dock', variant: 'default' },
  { action: 'stop', icon: 'stop', variant: 'default' },
  { action: 'locate', icon: 'locate', variant: 'default' },
] as const
type Action = (typeof COMMANDS)[number]['action']

const { t } = useI18n()
const robot = useRobotStore()
const running = ref<Action | null>(null)

async function send(action: Action) {
  running.value = action
  if (await robot.command({ action }, msg(`command.${action}`))) emit('sent')
  running.value = null
}
</script>

<template>
  <div class="commands" role="group" :aria-label="t('command.title')" :class="size">
    <AppButton
      v-for="{ action, icon, variant } in COMMANDS"
      :key="action"
      :icon="icon"
      :variant="variant"
      :size="size"
      :busy="running === action"
      @click="send(action)"
    >
      {{ t(`command.${action}`) }}
    </AppButton>
  </div>
</template>

<style scoped>
.commands {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(8.5rem, 1fr));
  gap: 0.5rem;
}
.commands.sm {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}
</style>
