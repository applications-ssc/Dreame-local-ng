<script setup lang="ts">
import { watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'
import AppHeader from '@/components/layout/AppHeader.vue'
import DialogHost from '@/components/layout/DialogHost.vue'
import ToastHost from '@/components/layout/ToastHost.vue'
import { usePolling } from '@/composables/usePolling'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'

const APP_NAME = 'Dreame Local NG'

const { t, locale } = useI18n({ useScope: 'global' })
const route = useRoute()
const settings = useSettingsStore()
const robot = useRobotStore()

watch(() => settings.locale, (value) => (locale.value = value), { immediate: true })
watchEffect(() => {
  document.documentElement.lang = settings.locale
  if (settings.chosenTheme) document.documentElement.dataset.theme = settings.theme
  document.title = route.name && route.name !== 'home' ? `${t(route.meta.title)} – ${APP_NAME}` : APP_NAME
})

usePolling(robot.refresh, () => route.meta.statePoll ?? 5000)
</script>

<template>
  <a class="skip" href="#main" @click.prevent="($event.view?.document.getElementById('main'))?.focus()">{{ t('app.skip') }}</a>
  <AppHeader />
  <RouterView />
  <ToastHost />
  <DialogHost />
</template>

<style scoped>
.skip {
  position: absolute;
  left: 0.5rem;
  top: -3rem;
  z-index: 60;
  padding: 0.5rem 0.8rem;
  border-radius: var(--r-sm);
  background: var(--ink);
  color: var(--bg);
}
.skip:focus {
  top: 0.5rem;
}
</style>
