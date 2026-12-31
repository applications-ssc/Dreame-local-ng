<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { backupImageUrl } from '@/api'
import type { Backup } from '@/api/types'
import AppSelect from '@/components/base/AppSelect.vue'
import CardBox from '@/components/base/CardBox.vue'

const { backup } = defineProps<{ backup: Backup }>()

const { t, d } = useI18n()
const member = ref(backup.images[0])
const options = computed(() => backup.images.map((name) => ({ value: name, label: name })))
const time = computed(() => {
  const date = new Date(backup.time)
  return Number.isNaN(date.getTime()) ? backup.time : d(date, 'dateTime')
})
const meta = computed(() =>
  t('backups.meta', {
    slot: backup.slot,
    maps: backup.map_ids.join(', ') || '?',
    size: Math.round(backup.size / 1024),
  }),
)
</script>

<template>
  <CardBox class="backup">
    <div class="head">
      <strong>{{ time }}</strong>
      <span>{{ meta }}</span>
      <AppSelect v-if="options.length" v-model="member" class="select" :options="options" :aria-label="t('backups.choose')" />
    </div>
    <img v-if="member" :src="backupImageUrl(backup.slot, backup.file, member)" :alt="t('backups.image', { time })" loading="lazy" />
  </CardBox>
</template>

<style scoped>
.backup {
  display: grid;
  gap: 0.6rem;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem 1rem;
}
.select {
  width: auto;
  max-width: 100%;
}
img {
  max-width: 100%;
  height: auto;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--map-bg);
}
</style>
