<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from '@/components/base/AppButton.vue'
import AppIcon from '@/components/base/AppIcon.vue'
import AppSelect from '@/components/base/AppSelect.vue'
import StatusPill from '@/components/base/StatusPill.vue'
import { useText } from '@/composables/useText'
import { LOCALES, type Locale } from '@/i18n'
import { PAGES } from '@/router'
import { useRobotStore } from '@/stores/robot'
import { useSettingsStore } from '@/stores/settings'

const LOW_BATTERY = 20
const TONES = { connecting: 'neutral', lost: 'warn', online: 'ok', offline: 'danger' } as const

const { t } = useI18n()
const { label } = useText()
const settings = useSettingsStore()
const robot = useRobotStore()

const robotOptions = computed(() =>
  robot.robots.map(({ did, name, online }) => ({
    value: did,
    label: online ? name : t('app.robotOffline', { name }),
  })),
)
const localeOptions = Object.entries(LOCALES).map(([value, name]) => ({ value: value as Locale, label: name }))
const clients = computed(
  () => robot.state?.clients?.map((client) => client.client_id).join(', ') || t('connection.noClients'),
)
const stateLabel = computed(() => {
  const state = robot.state?.state
  return label('enum.stateShort', state, label('enum.state', state))
})
</script>

<template>
  <header class="top" :class="{ multi: robotOptions.length > 1 }">
    <div class="brand">
      Dreame Local NG <small v-if="robot.state?.version">{{ `v${robot.state.version}` }}</small>
    </div>
    <AppSelect
      v-if="robotOptions.length > 1"
      class="compact"
      :model-value="robot.state?.did"
      :options="robotOptions"
      :aria-label="t('app.robot')"
      @update:model-value="robot.select"
    />
    <nav :aria-label="t('app.mainNav')">
      <RouterLink v-for="page in PAGES" :key="page.name" :to="{ name: page.name }">
        <AppIcon :name="page.meta.icon" />{{ t(page.meta.title) }}
      </RouterLink>
    </nav>
    <StatusPill :tone="TONES[robot.connection]" :title="clients">{{ t(`connection.${robot.connection}`) }}</StatusPill>
    <template v-if="robot.connection === 'online' && robot.state">
      <StatusPill
        v-if="robot.state.battery !== null"
        icon="batt"
        :tone="robot.state.battery < LOW_BATTERY ? 'danger' : 'neutral'"
        :title="t('connection.battery', { value: robot.state.battery })"
      >
        {{ t('home.percent', { n: robot.state.battery }) }}
      </StatusPill>
      <StatusPill icon="mk-bolt" :title="robot.state.state">{{ stateLabel }}</StatusPill>
    </template>
    <AppSelect v-model="settings.locale" class="compact" :options="localeOptions" :aria-label="t('app.language')" />
    <AppButton
      class="theme"
      variant="quiet"
      :icon="settings.theme === 'dark' ? 'sun' : 'moon'"
      :label="t(settings.theme === 'dark' ? 'app.themeLight' : 'app.themeDark')"
      @click="settings.toggleTheme"
    />
  </header>
</template>

<style scoped>
.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem 0.75rem;
  padding: 0.6rem max(1rem, env(safe-area-inset-right)) 0.4rem max(1rem, env(safe-area-inset-left));
}
.brand {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  margin-right: auto;
  font-weight: 650;
  letter-spacing: -0.01em;
  white-space: nowrap;
}
.brand small {
  color: var(--muted);
  font-size: 0.8125rem;
  font-weight: 400;
}
nav {
  display: flex;
  flex-wrap: wrap;
  gap: 0.15rem;
  order: 5;
  width: 100%;
}
nav a {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  min-height: 2.5rem;
  padding: 0.4rem 0.75rem;
  border-radius: 999px;
  color: var(--muted);
  font-size: 0.9375rem;
  font-weight: 600;
  text-decoration: none;
  transition:
    background-color 0.15s,
    color 0.15s;
}
nav a:hover {
  background: var(--surface-2);
  color: var(--ink);
}
nav a[aria-current='page'] {
  background: var(--accent-soft);
  color: var(--accent-ink);
}
.compact {
  width: auto;
  max-width: 11rem;
  min-height: 2.25rem;
  padding: 0.25rem 0.5rem;
  font-size: 0.875rem;
}
.theme {
  width: 2.5rem;
  padding: 0;
  border-radius: 50%;
}
@media (pointer: coarse) {
  nav a {
    min-height: 2.75rem;
  }
}
@media (max-width: 30rem) {
  nav {
    gap: 0;
  }
  nav a {
    gap: 0.3rem;
    padding-inline: 0.5rem;
    font-size: 0.875rem;
  }
}
/* Eine Zeile reicht erst auf breiten Fenstern und nur ohne Roboterauswahl. */
@media (min-width: 94rem) {
  .top:not(.multi) .brand {
    margin-right: 0;
  }
  .top:not(.multi) nav {
    order: 0;
    width: auto;
    margin-right: auto;
    margin-left: 0.5rem;
  }
}
</style>
