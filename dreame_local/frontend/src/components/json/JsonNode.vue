<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { JsonValue } from '@/api/types'
import { isContainer } from '@/lib/json'

const props = defineProps<{
  value: JsonValue
  /** Name im übergeordneten Objekt; fehlt bei der Wurzel */
  name?: string
  /** So viele Ebenen sind anfangs aufgeklappt. */
  openLevels: number
}>()

const { t } = useI18n()
const isOpen = ref(props.openLevels > 0)
const entries = computed(() => (isContainer(props.value) ? Object.entries(props.value as object) : []))
const isFoldable = computed(() => entries.value.length > 0)
const brackets = computed(() => (Array.isArray(props.value) ? ['[', ']'] : ['{', '}']))
const toggleLabel = computed(() =>
  t(isOpen.value ? 'json.collapse' : 'json.expand', { key: props.name ?? t('json.root') }),
)
const type = computed(() => (props.value === null ? 'null' : typeof props.value))
</script>

<template>
  <div class="node">
    <button v-if="isFoldable" type="button" class="toggle" :aria-expanded="isOpen" :aria-label="toggleLabel" @click="isOpen = !isOpen" />
    <span v-if="name !== undefined" class="name">{{ name }}<span class="mark">: </span></span>
    <template v-if="isContainer(value)">
      <span class="mark">{{ brackets[0] }}</span>
      <template v-if="isFoldable && isOpen">
        <div class="children">
          <JsonNode v-for="[key, entry] in entries" :key="key" :name="key" :value="entry" :open-levels="openLevels - 1" />
        </div>
      </template>
      <button v-else-if="isFoldable" type="button" class="count" tabindex="-1" aria-hidden="true" @click="isOpen = true">
        {{ t('json.items', { n: entries.length }, entries.length) }}
      </button>
      <span class="mark">{{ brackets[1] }}</span>
    </template>
    <span v-else :class="type">{{ JSON.stringify(value) }}</span>
  </div>
</template>

<style scoped>
.node {
  position: relative;
  padding-left: 1rem;
  overflow-wrap: anywhere;
}
.children {
  border-left: 1px solid var(--line);
}
.toggle {
  position: absolute;
  left: 0;
  top: 0;
  width: 1rem;
  height: 1.4em;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.toggle::before {
  content: '';
  display: block;
  width: 0;
  height: 0;
  margin-left: 0.2rem;
  border-block: 0.27rem solid transparent;
  border-left: 0.4rem solid currentColor;
  transition: transform 0.12s;
}
.toggle[aria-expanded='true']::before {
  transform: rotate(90deg);
}
.count {
  padding: 0 0.35rem;
  border: 0;
  border-radius: 99px;
  background: var(--surface-2);
  color: var(--muted);
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
}
.name {
  color: var(--accent-ink);
}
.mark,
.null {
  color: var(--muted);
}
.string {
  color: var(--ok);
}
.number,
.boolean {
  color: var(--warn);
}
</style>
