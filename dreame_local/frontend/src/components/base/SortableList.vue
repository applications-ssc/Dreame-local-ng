<script setup lang="ts" generic="T extends { id: number }">
import { computed, onBeforeUnmount, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import AppButton from './AppButton.vue'

/**
 * Liste, deren Einträge sich ziehen oder mit Pfeilknöpfen umreihen lassen. Die Reihenfolge gehört dem
 * Aufrufer: `reorder` nennt die neue Folge der umreihbaren Einträge und den verschobenen.
 */
const {
  items,
  nameOf,
  enabled = true,
  canMove = () => true,
} = defineProps<{
  items: T[]
  nameOf: (item: T) => string
  enabled?: boolean
  canMove?: (item: T) => boolean
}>()
const emit = defineEmits<{ reorder: [ids: number[], moved: number] }>()
defineSlots<{ default(props: { item: T }): unknown }>()

const { t } = useI18n()
const list = useTemplateRef('list')

const drag = ref<{ id: number; ids: number[] } | null>(null)
let endDrag: (() => void) | null = null

const shown = computed(() => {
  const order = drag.value?.ids
  return order ? order.flatMap((id) => items.find((item) => item.id === id) ?? []) : items
})
const movableIds = computed(() => items.filter(canMove).map((item) => item.id))
const isMovable = (item: T) => enabled && canMove(item)

function step(id: number, offset: -1 | 1) {
  const ids = [...movableIds.value]
  const from = ids.indexOf(id)
  const to = from + offset
  if (to < 0 || to >= ids.length) return
  ids.splice(from, 1)
  ids.splice(to, 0, id)
  emit('reorder', ids, id)
}

function startDrag(event: PointerEvent, item: T) {
  const row = (event.currentTarget as HTMLElement).closest('li')
  if (event.button > 0 || !row || endDrag) return
  event.preventDefault()
  const box = row.getBoundingClientRect()
  const grip = event.clientY - box.top
  // Eine Kopie folgt dem Zeiger, der Eintrag selbst wandert als Platzhalter durch die Liste.
  const ghost = row.cloneNode(true) as HTMLElement
  ghost.classList.add('ghost')
  // Die Auswahl eines <select> gehört nicht zum geklonten Markup.
  const selects = row.querySelectorAll('select')
  ghost.querySelectorAll('select').forEach((copy, index) => (copy.selectedIndex = selects[index]?.selectedIndex ?? -1))
  Object.assign(ghost.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px` })
  document.body.append(ghost)
  drag.value = { id: item.id, ids: items.map((entry) => entry.id) }

  const move = ({ clientY }: PointerEvent) => {
    ghost.style.top = `${clientY - grip}px`
    if (!drag.value) return
    const others = drag.value.ids.filter((id) => id !== item.id)
    const rows = [...(list.value?.children ?? [])] as HTMLElement[]
    const before = rows.find((entry) => {
      const { top, height } = entry.getBoundingClientRect()
      const id = Number(entry.dataset.id)
      return id !== item.id && movableIds.value.includes(id) && clientY < top + height / 2
    })
    const lastMovable = others.reduce((last, id, index) => (movableIds.value.includes(id) ? index : last), -1)
    others.splice(before ? others.indexOf(Number(before.dataset.id)) : lastMovable + 1, 0, item.id)
    drag.value = { id: item.id, ids: others }
  }
  const stop = () => {
    endDrag = null
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', drop)
    window.removeEventListener('pointercancel', stop)
    document.body.style.userSelect = ''
    ghost.remove()
    drag.value = null
  }
  const drop = () => {
    const ids = (drag.value?.ids ?? []).filter((id) => movableIds.value.includes(id))
    const changed = ids.join() !== movableIds.value.join()
    stop()
    if (changed) emit('reorder', ids, item.id)
  }
  // Am Fenster, weil das Umhängen der Zeile die Zeigerbindung beenden würde.
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', drop)
  window.addEventListener('pointercancel', stop)
  document.body.style.userSelect = 'none'
  endDrag = stop
}
onBeforeUnmount(() => endDrag?.())
</script>

<template>
  <ul ref="list">
    <li v-for="item in shown" :key="item.id" :data-id="item.id" :class="{ dragging: drag?.id === item.id }">
      <div v-if="isMovable(item)" class="handle">
        <span class="grip" role="img" :aria-label="t('common.drag')" :title="t('common.drag')" @pointerdown="startDrag($event, item)">⠿</span>
        <AppButton variant="quiet" size="sm" class="step" :label="t('common.moveUp', { name: nameOf(item) })" @click="step(item.id, -1)">↑</AppButton>
        <AppButton variant="quiet" size="sm" class="step" :label="t('common.moveDown', { name: nameOf(item) })" @click="step(item.id, 1)">↓</AppButton>
      </div>
      <div class="content"><slot :item="item" /></div>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: grid;
  gap: 0.2rem;
}
li {
  display: flex;
  align-items: center;
  gap: 0.15rem;
}
.content {
  flex: 1;
  min-width: 0;
}
.handle {
  display: grid;
  flex: none;
  grid-template-columns: auto auto;
  align-items: center;
}
.grip {
  display: inline-flex;
  grid-row: span 2;
  align-items: center;
  align-self: stretch;
  justify-content: center;
  width: 1.75rem;
  color: var(--muted);
  font-size: 1.1rem;
  cursor: grab;
  touch-action: none;
  user-select: none;
  -webkit-user-select: none;
}
.step {
  min-height: 1.6rem;
  padding: 0 0.45rem;
}
@media (pointer: coarse) {
  .step {
    min-height: 2.25rem;
  }
}
.dragging {
  opacity: 0.4;
  outline: 2px solid var(--accent);
}
.ghost {
  position: fixed;
  z-index: 1000;
  pointer-events: none;
  opacity: 0.6;
  border-radius: var(--r-sm);
  background: var(--surface-2);
  box-shadow: 0 4px 14px rgb(0 0 0 / 0.3);
}
</style>
