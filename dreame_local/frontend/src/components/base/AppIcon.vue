<script setup lang="ts">
import { iconHref } from '@/assets/icons'

defineProps<{ name: string }>()
</script>

<template>
  <svg class="icon" aria-hidden="true" focusable="false"><use :href="iconHref(name)" /></svg>
</template>

<style scoped>
.icon {
  width: 1.25rem;
  height: 1.25rem;
  flex: none;
}
</style>
