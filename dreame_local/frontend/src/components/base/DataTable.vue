<script setup lang="ts" generic="C extends string, R extends { key: string | number }">
export interface Column<K> {
  id: K
  label: string
  numeric?: boolean
  mono?: boolean
  /** Zeilenüberschrift */
  header?: boolean
}

defineProps<{ caption: string; columns: Column<C>[]; rows: R[] }>()
defineSlots<Record<C, (props: { row: R }) => unknown>>()
</script>

<template>
  <div class="frame">
    <table>
      <caption class="sr-only">{{ caption }}</caption>
      <thead>
        <tr>
          <th v-for="column in columns" :key="column.id" scope="col" :class="{ numeric: column.numeric }">
            {{ column.label }}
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
table {
  width: 100%;
  border-collapse: collapse;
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
