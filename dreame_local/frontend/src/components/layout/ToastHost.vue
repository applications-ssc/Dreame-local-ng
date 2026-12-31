<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/base/AppIcon.vue'
import { useText } from '@/composables/useText'
import { useUiStore } from '@/stores/ui'

const ICONS = { ok: 'check', info: 'info', warn: 'alert', err: 'alert' }

const { t } = useI18n()
const { text } = useText()
const ui = useUiStore()
</script>

<template>
  <div class="toasts" role="status" aria-live="polite">
    <div v-for="toast in ui.toasts" :key="toast.id" class="toast" :class="toast.kind" :role="toast.kind === 'err' ? 'alert' : undefined">
      <AppIcon :name="ICONS[toast.kind]" />
      <div class="text">
        <strong>{{ text(toast.title) }}</strong>
        <div v-if="toast.detail">{{ text(toast.detail) }}</div>
      </div>
      <button type="button" :aria-label="t('common.closeMessage')" @click="ui.dismiss(toast.id)"><AppIcon name="x" /></button>
    </div>
  </div>
</template>

<style scoped>
.toasts {
  position: fixed;
  left: 50%;
  bottom: max(1rem, env(safe-area-inset-bottom));
  z-index: 50;
  display: grid;
  gap: 0.5rem;
  width: min(30rem, calc(100vw - 2rem));
  transform: translateX(-50%);
  pointer-events: none;
}
.toast {
  display: flex;
  align-items: flex-start;
  gap: 0.6rem;
  padding: 0.7rem 0.75rem 0.7rem 0.9rem;
  border-radius: var(--r);
  background: var(--ink);
  color: var(--bg);
  box-shadow: var(--shadow);
  pointer-events: auto;
  animation: rise 0.24s cubic-bezier(0.16, 1, 0.3, 1);
}
.err {
  background: var(--danger);
  color: var(--on-danger);
}
.text {
  flex: 1;
  overflow-wrap: anywhere;
}
button {
  display: grid;
  place-items: center;
  width: 1.75rem;
  height: 1.75rem;
  margin: -0.2rem 0;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  opacity: 0.8;
  cursor: pointer;
}
button:hover {
  background: rgb(127 127 127 / 0.25);
  opacity: 1;
}
</style>
