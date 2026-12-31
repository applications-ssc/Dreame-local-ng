import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'
import { getBackups } from '@/api'
import type { Backup } from '@/api/types'

export const useBackupsStore = defineStore('backups', () => {
  const items = shallowRef<Backup[]>([])
  const status = ref<'loading' | 'ready' | 'failed'>('loading')

  async function load() {
    try {
      items.value = await getBackups()
      status.value = 'ready'
    } catch {
      status.value = 'failed'
    }
  }

  return { items, status, load }
})
