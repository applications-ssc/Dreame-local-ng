<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AlertBox from '@/components/base/AlertBox.vue'
import { useRobotStore } from '@/stores/robot'

const { t } = useI18n()
const robot = useRobotStore()
</script>

<template>
  <AlertBox v-if="robot.connection === 'lost'" kind="warn" :title="t('connection.lostTitle')">
    {{ t('connection.lostText') }}
  </AlertBox>
  <AlertBox v-else-if="robot.isOffline" kind="warn" :title="t('connection.offlineTitle')">
    {{ t('connection.offlineText') }}
  </AlertBox>
</template>
