<script setup lang="ts">
import { computed } from 'vue'
import AppButton from '@/components/base/AppButton.vue'
import { useText } from '@/composables/useText'
import { useMapStore } from '@/stores/map'

/** Steht an der Stelle der Karte, solange es keine zu zeigen gibt. */
const { t, text } = useText()
const map = useMapStore()

const reason = computed(() => {
  if (map.imageFailed) return t('map.imageFailed')
  return map.loadError ? text(map.loadError) : ''
})
</script>

<template>
  <div class="message" role="status">
    <template v-if="map.status === 'loading'"><h2>{{ t('map.loading') }}</h2></template>
    <template v-else-if="map.status === 'missing'">
      <h2>{{ t('map.noMap') }}</h2>
      <p>{{ t('map.noMapText') }}</p>
      <div class="actions">
        <AppButton variant="primary" :busy="map.busy" @click="map.requestMap">{{ t('map.request') }}</AppButton>
        <AppButton @click="map.load">{{ t('map.checkAgain') }}</AppButton>
      </div>
    </template>
    <template v-else>
      <h2>{{ t('map.loadFailed') }}</h2>
      <p>{{ reason }}</p>
      <AppButton variant="primary" @click="map.retry">{{ t('map.retry') }}</AppButton>
    </template>
  </div>
</template>

<style scoped>
.message {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 0.6rem;
  padding: 1.25rem;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r);
  background: var(--surface);
  text-align: center;
}
h2 {
  font-size: 1.0625rem;
  text-wrap: balance;
}
p {
  max-width: 28rem;
  color: var(--muted);
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.5rem;
}
</style>
