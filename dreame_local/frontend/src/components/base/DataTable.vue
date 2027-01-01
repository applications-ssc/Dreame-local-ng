<script setup lang="ts" generic="C extends string, R extends { key: string | number }">
import AppIcon from './AppIcon.vue'

export interface Column<K> {
  id: K
  label: string
  numeric?: boolean
  mono?: boolean
  /** Zeilenüberschrift */
  header?: boolean
  /** Sortierbar: aktuelle Richtung und was der nächste Klick bewirkt */
  sort?: { direction: 'asc' | 'desc' | 'none'; hint: string }
}

const ARIA_SORT = { asc: 'ascending', desc: 'descending', none: 'none' } as const

defineProps<{
  caption: string
  columns: Column<C>[]
  rows: R[]
  /** Zeilen scrollen unter dem feststehenden Kopf; die Höhe begrenzt die umgebende Komponente. */
  scrolls?: boolean
}>()
defineEmits<{ sort: [column: C] }>()
defineSlots<Record<C, (props: { row: R }) => unknown>>()
</script>

<template>
  <div
    class="frame"
    :class="{ scrolls }"
    :role="scrolls ? 'region' : undefined"
    :aria-label="scrolls ? caption : undefined"
    :tabindex="scrolls ? 0 : undefined"
  >
    <table>
      <caption class="sr-only">{{ caption }}</caption>
      <thead>
        <tr>
          <th
            v-for="column in columns"
            :key="column.id"
            scope="col"
            :class="{ numeric: column.numeric }"
            :aria-sort="column.sort && ARIA_SORT[column.sort.direction]"
          >
            <button v-if="column.sort" type="button" :title="column.sort.hint" @click="$emit('sort', column.id)">
              {{ column.label }}<AppIcon :name="`sort-${column.sort.direction}`" />
            </button>
            <template v-else>{{ column.label }}</template>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.key">
          <component
            :is="column.header ? 'th' : 'td'"
            v-for="column in columns"
            :key="column.id"
            :scope="column.header ? 'row' : undefined"
            :class="{ numeric: column.numeric, mono: column.mono }"
          >
            <slot :name="column.id" :row="row" />
          </component>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.frame {
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--surface);
  overflow: hidden;
}
.scrolls {
  position: relative;
  overflow: auto;
}
.scrolls thead th {
  position: sticky;
  top: 0;
  z-index: 1;
}
table {
  width: 100%;
  /* Nicht `collapse`: Der feststehende Kopf verlöre beim Scrollen seine Linie. */
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.875rem;
}
th,
td {
  padding: 0.45rem 0.7rem;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}
tbody tr:last-child > * {
  border-bottom: 0;
}
thead th {
  background: var(--surface-2);
  color: var(--muted);
  font-size: 0.8125rem;
  font-weight: 650;
}
thead button {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  width: calc(100% + 1.4rem);
  margin: -0.45rem -0.7rem;
  padding: 0.45rem 0.7rem;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
thead button:hover,
th:not([aria-sort='none']) > button {
  color: var(--ink);
}
thead button:focus-visible {
  outline-offset: -2px;
}
thead .icon {
  width: 1rem;
  height: 1rem;
}
@media (pointer: coarse) {
  thead button {
    min-height: 2.75rem;
  }
}
th[scope='row'] {
  width: 45%;
  color: var(--muted);
  font-weight: 500;
}
.numeric {
  text-align: right;
  white-space: nowrap;
}
.mono {
  font-family: var(--mono);
  font-size: 0.8125rem;
}
</style>
