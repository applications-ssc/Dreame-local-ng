<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AlertBox from '@/components/base/AlertBox.vue'
import { FALLBACK_LOCALE } from '@/i18n'
import { useRobotStore } from '@/stores/robot'

/** Fehlermeldung des Roboters mit Erklärung und Bild; die Texte liefert der Server je Sprache. */
const { t, locale } = useI18n()
const robot = useRobotStore()

const problem = computed(() => {
  const state = robot.state
  if (!state?.error) return null
  const known = state.error_texts[locale.value] ?? state.error_texts[FALLBACK_LOCALE]
  const title = known?.title ?? t('home.unknownErrorTech', { tech: state.error })
  return {
    title: state.error_code === null ? title : t('home.errorCode', { title, code: state.error_code }),
    description: known?.desc,
    image: state.error_image,
  }
})
</script>

<template>
  <AlertBox v-if="problem" kind="err" :title="t('home.error')">
    <p>{{ problem.title }}</p>
    <p v-if="problem.description">{{ problem.description }}</p>
    <img v-if="problem.image" :src="problem.image" :alt="t('home.errorImage')" />
  </AlertBox>
</template>

<style scoped>
img {
  max-width: min(100%, 16rem);
  max-height: 12rem;
  margin-top: 0.5rem;
  border-radius: var(--r-sm);
}
</style>
