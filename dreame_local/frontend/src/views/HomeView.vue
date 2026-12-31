<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import CardBox from '@/components/base/CardBox.vue'
import PageLayout from '@/components/layout/PageLayout.vue'
import CleaningParameters from '@/components/robot/CleaningParameters.vue'
import ConnectionAlerts from '@/components/robot/ConnectionAlerts.vue'
import RobotCommands from '@/components/robot/RobotCommands.vue'
import RobotError from '@/components/robot/RobotError.vue'
import RobotStatus from '@/components/robot/RobotStatus.vue'

const { t } = useI18n()
</script>

<template>
  <PageLayout :title="t('nav.home')" hide-title>
    <div class="stack">
      <ConnectionAlerts />
      <RobotError />
      <RobotStatus />
      <CardBox :title="t('command.title')"><RobotCommands /></CardBox>
      <CleaningParameters />
    </div>
  </PageLayout>
</template>

<style scoped>
.stack {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
}
</style>
