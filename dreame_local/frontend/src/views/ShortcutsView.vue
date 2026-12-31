<script setup lang="ts">
import { onMounted } from 'vue'
import AppButton from '@/components/base/AppButton.vue'
import PageLayout from '@/components/layout/PageLayout.vue'
import ShortcutCard from '@/components/shortcuts/ShortcutCard.vue'
import ShortcutEditor from '@/components/shortcuts/ShortcutEditor.vue'
import { useText } from '@/composables/useText'
import { useShortcutsStore } from '@/stores/shortcuts'

const HA_ATTRIBUTE = 'shortcuts'
const HA_SERVICE = 'dreame_vacuum.vacuum_start_shortcut'

const { t, text } = useText()
const shortcuts = useShortcutsStore()
onMounted(shortcuts.load)
</script>

<template>
  <PageLayout :title="t('shortcuts.title')">
    <template #hint>
      <i18n-t keypath="shortcuts.hint" scope="global">
        <template #attribute><code>{{ HA_ATTRIBUTE }}</code></template>
        <template #service><code>{{ HA_SERVICE }}</code></template>
      </i18n-t>
    </template>
    <div class="stack">
      <p v-if="shortcuts.status" class="note" role="status">{{ text(shortcuts.status) }}</p>
      <p v-if="shortcuts.overview && !shortcuts.items.length" class="note">
        {{ t(shortcuts.overview.ok ? 'shortcuts.empty' : 'shortcuts.emptyUnknown') }}
      </p>
      <ShortcutCard v-for="shortcut in shortcuts.items" :key="shortcut.id" :shortcut="shortcut" />
      <div class="actions">
        <AppButton variant="primary" :disabled="!shortcuts.overview" @click="shortcuts.edit(null)">{{ t('shortcuts.new') }}</AppButton>
        <AppButton :busy="shortcuts.loading" @click="shortcuts.load">{{ t('shortcuts.reload') }}</AppButton>
      </div>
      <ShortcutEditor v-if="shortcuts.draft" :key="shortcuts.draft.id ?? 'new'" />
    </div>
  </PageLayout>
</template>

<style scoped>
.stack {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.8rem;
}
.note {
  color: var(--muted);
  font-size: 0.875rem;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
</style>
