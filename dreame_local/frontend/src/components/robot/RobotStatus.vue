<script setup lang="ts">
import { computed } from 'vue'
import CardBox from '@/components/base/CardBox.vue'
import { useText } from '@/composables/useText'
import { useRobotStore } from '@/stores/robot'

const LOW_BATTERY = 20

const { t, label } = useText()
const robot = useRobotStore()

const activity = computed(() => robot.state?.ha_state)
const battery = computed(() => robot.state?.battery ?? null)
const facts = computed(() => {
  const state = robot.state
  return [
    { id: 'area', label: t('home.area'), value: state?.cleaned_area != null ? t('home.squareMetres', { n: state.cleaned_area }) : '–' },
    { id: 'time', label: t('home.time'), value: state?.cleaning_time != null ? t('home.minutes', { n: state.cleaning_time }) : '–' },
    { id: 'firmware', label: t('home.firmware'), value: state?.ver || '–' },
    {
      id: 'clients',
      label: t('home.clients'),
      value: state ? state.clients?.map((client) => client.client_id).join(', ') || t('home.noClients') : '–',
      wide: true,
    },
  ]
})
</script>

<template>
  <CardBox class="status" :class="{ stale: robot.connection === 'lost' }">
    <div class="line">
      <span class="live" :class="activity" aria-hidden="true" />
      <div>
        <p class="state" :title="robot.state?.state">
          <span class="sr-only">{{ t('home.state') }}: </span>{{ label('enum.state', robot.state?.state) }}
        </p>
        <p v-if="activity" class="activity">{{ label('enum.activity', activity, '') }}</p>
      </div>
    </div>
    <div class="battery">
      <span>{{ t('home.battery') }}</span>
      <strong>{{ battery === null ? '–' : t('home.percent', { n: battery }) }}</strong>
      <div
        class="bar"
        role="meter"
        :aria-label="t('home.batteryLevel')"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="battery ?? undefined"
      >
        <i :class="{ low: battery !== null && battery < LOW_BATTERY }" :style="{ width: `${battery ?? 0}%` }" />
      </div>
    </div>
    <dl>
      <div v-for="fact in facts" :key="fact.id" :class="{ wide: fact.wide }">
        <dt>{{ fact.label }}</dt>
        <dd>{{ fact.value }}</dd>
      </div>
    </dl>
  </CardBox>
</template>

<style scoped>
.status {
  display: grid;
  gap: 1rem;
}
.stale > * {
  opacity: 0.5;
}
.line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}
.live {
  flex: none;
  width: 0.75rem;
  height: 0.75rem;
  border-radius: 50%;
  background: var(--muted);
}
.docked,
.cleaning {
  background: var(--ok);
}
.cleaning {
  animation: breathe 2.4s ease-in-out infinite;
}
.returning,
.paused {
  background: var(--warn);
}
.error {
  background: var(--danger);
}
@keyframes breathe {
  0%,
  100% {
    box-shadow: 0 0 0 0 var(--ok);
    opacity: 1;
  }
  50% {
    box-shadow: 0 0 0 0.45rem transparent;
    opacity: 0.55;
  }
}
.state {
  font-size: 1.75rem;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.02em;
}
.activity,
.battery span,
dt {
  color: var(--muted);
}
.battery {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}
.battery strong {
  min-width: 3.25rem;
  font-weight: 650;
}
.bar {
  flex: 1;
  max-width: 18rem;
  height: 0.625rem;
  border: 1px solid var(--line);
  border-radius: 99px;
  background: var(--surface-2);
  overflow: hidden;
}
.bar i {
  display: block;
  height: 100%;
  border-radius: 99px;
  background: var(--ok);
  transition: width 0.7s cubic-bezier(0.16, 1, 0.3, 1);
}
.bar .low {
  background: var(--danger);
}
dl {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr));
  gap: 0.75rem 1.25rem;
}
dt {
  font-size: 0.8125rem;
}
dd {
  font-weight: 600;
  overflow-wrap: anywhere;
}
.wide {
  grid-column: 1 / -1;
}
</style>
