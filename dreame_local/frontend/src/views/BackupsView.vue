<script setup lang="ts">
import { onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AlertBox from '@/components/base/AlertBox.vue'
import BackupCard from '@/components/backups/BackupCard.vue'
import PageLayout from '@/components/layout/PageLayout.vue'
import { useBackupsStore } from '@/stores/backups'

const { t } = useI18n()
const backups = useBackupsStore()
onMounted(backups.load)
</script>

<template>
  <PageLayout :title="t('backups.title')">
    <template #hint>{{ t('backups.hint') }}</template>
    <AlertBox v-if="backups.status === 'failed'" kind="err">{{ t('backups.failed') }}</AlertBox>
    <p v-else-if="backups.status === 'loading'" role="status">{{ t('backups.loading') }}</p>
    <p v-else-if="!backups.items.length">{{ t('backups.empty') }}</p>
    <ul class="list">
      <li v-for="backup in backups.items" :key="`${backup.slot}/${backup.file}`"><BackupCard :backup="backup" /></li>
    </ul>
  </PageLayout>
</template>

<style scoped>
.list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
}
</style>
