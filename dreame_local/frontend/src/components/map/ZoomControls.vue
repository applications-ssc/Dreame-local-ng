<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import { MAX_ZOOM } from '@/composables/useMapZoom'

const { zoom } = defineProps<{ zoom: number }>()
defineEmits<{ in: []; out: []; reset: [] }>()

const { t } = useI18n()
const rounded = computed(() => Math.round(zoom * 10) / 10)
</script>

<template>
  <div class="zoom" role="group" :aria-label="t('map.zoom')">
    <AppButton size="sm" variant="quiet" icon="minus" :label="t('map.zoomOut')" :disabled="zoom <= 1.001" @click="$emit('out')" />
    <AppButton size="sm" variant="quiet" :title="t('map.zoomReset')" @click="$emit('reset')">
      <span class="sr-only">{{ t('map.zoomReset') }}</span>{{ t('map.zoomValue', { n: rounded }) }}
    </AppButton>
    <AppButton size="sm" variant="quiet" icon="plus" :label="t('map.zoomIn')" :disabled="zoom >= MAX_ZOOM - 0.001" @click="$emit('in')" />
  </div>
</template>

<style scoped>
.zoom {
  display: flex;
  flex: none;
  align-items: center;
}
.zoom > * {
  min-width: 2.75rem;
}
</style>
