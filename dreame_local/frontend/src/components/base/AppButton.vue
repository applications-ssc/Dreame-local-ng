<script setup lang="ts">
import AppIcon from './AppIcon.vue'

const {
  icon = undefined,
  variant = 'default',
  size = 'md',
  busy = false,
  disabled = false,
  pressed = undefined,
  label = undefined,
} = defineProps<{
  icon?: string
  variant?: 'default' | 'primary' | 'danger' | 'quiet' | 'quiet-danger'
  size?: 'md' | 'sm'
  /** Befehl läuft: gesperrt und als beschäftigt gemeldet */
  busy?: boolean
  disabled?: boolean
  /** Umschalter: gedrückt oder nicht */
  pressed?: boolean
  /** Bezeichnung für Knöpfe, deren Inhalt allein nicht reicht (Symbol, Zeichen) */
  label?: string
}>()
</script>

<template>
  <button
    type="button"
    class="button"
    :class="[variant, size]"
    :disabled="disabled || busy"
    :aria-busy="busy || undefined"
    :aria-pressed="pressed"
    :aria-label="label"
    :title="label"
  >
    <AppIcon v-if="icon" :name="icon" />
    <slot />
  </button>
</template>

<style scoped>
.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  min-height: 2.5rem;
  padding: 0.45rem 0.95rem;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  background: var(--surface);
  color: var(--ink);
  font: inherit;
  font-weight: 600;
  font-size: 0.9375rem;
  line-height: 1.2;
  cursor: pointer;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
  transition:
    background-color 0.15s,
    border-color 0.15s,
    color 0.15s,
    transform 0.15s;
}
.sm {
  min-height: 2.125rem;
  padding: 0.25rem 0.65rem;
  font-size: 0.875rem;
}
.button:hover:not(:disabled) {
  background: var(--surface-2);
}
.button:active:not(:disabled) {
  transform: translateY(1px);
}
.button:disabled {
  color: var(--muted);
  border-color: var(--line);
  background: transparent;
  cursor: not-allowed;
  opacity: 0.8;
}
.button.primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--on-accent);
}
.button.primary:hover:not(:disabled) {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}
.button.primary:disabled {
  background: var(--surface-2);
  border-color: var(--line);
  color: var(--muted);
}
.button.danger {
  background: var(--danger);
  border-color: var(--danger);
  color: var(--on-danger);
}
.button.danger:hover:not(:disabled) {
  filter: brightness(0.92);
}
.button.quiet,
.button.quiet-danger {
  border-color: transparent;
  background: transparent;
}
.button.quiet:hover:not(:disabled),
.button.quiet-danger:hover:not(:disabled) {
  background: var(--surface-2);
}
.button.quiet-danger:not(:disabled) {
  color: var(--danger);
}
.button[aria-pressed='true'] {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent-ink);
}
.button[aria-busy='true'] {
  cursor: progress;
  opacity: 0.65;
}
@media (pointer: coarse) {
  .button {
    min-height: 2.75rem;
  }
}
@media (prefers-reduced-motion: reduce) {
  .button:active:not(:disabled) {
    transform: none;
  }
}
</style>
