<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import AppButton from '@/components/base/AppButton.vue'
import { useMapZoom } from '@/composables/useMapZoom'
import { useText } from '@/composables/useText'
import { isSideways } from '@/lib/geometry'
import { useEditorStore } from '@/stores/editor'
import { useMapStore } from '@/stores/map'
import MapLegend from './MapLegend.vue'
import MapMessage from './MapMessage.vue'
import MapOverlay from './MapOverlay.vue'
import MapSelect from './MapSelect.vue'
import RoomActionBar from './RoomActionBar.vue'
import ZoomControls from './ZoomControls.vue'

const { t } = useText()
const map = useMapStore()
const editor = useEditorStore()

/** Größe der Karte, wie sie nach der Drehung erscheint */
const size = computed(() => {
  if (!map.data) return null
  const { width, height } = map.data
  return isSideways(map.rotation) ? { width: height, height: width } : { width, height }
})
const viewport = useTemplateRef('viewport')
const content = useTemplateRef('content')
const overlay = useTemplateRef('overlay')
const { zoom, width, scale, zoomIn, zoomOut, reset } = useMapZoom(viewport, content, {
  size,
  isDrawing: () => editor.tool !== null,
  onPinch: () => overlay.value?.abort(),
})

const isVisible = computed(() => map.data !== null && !map.imageFailed)
const hint = computed(() => {
  if (map.status === 'loading') return t('map.loading')
  if (!isVisible.value) return t(map.status === 'missing' ? 'map.noMapHint' : 'map.unavailable')
  if (editor.tool === 'split') return t(editor.splitPoints.length ? 'actions.splitSecond' : 'actions.splitFirst')
  const n = editor.selected.length
  return n ? t('actions.selected', { n }, n) : t('actions.tapToSelect')
})
</script>

<template>
  <section class="stage" :aria-label="t('map.stage')">
    <div v-if="map.data" class="row">
      <MapSelect />
      <MapLegend :map="map.data" />
    </div>
    <div class="row">
      <p class="hint" aria-live="polite">{{ hint }}</p>
      <AppButton v-if="editor.tool" size="sm" icon="x" @click="editor.setTool(null)">{{ t('common.cancel') }}</AppButton>
      <span v-if="map.pending" class="pending" role="status">{{ t('map.updating') }}</span>
      <ZoomControls :zoom="zoom" @in="zoomIn" @out="zoomOut" @reset="reset" />
    </div>
    <div class="body">
      <div v-if="map.data && isVisible" ref="viewport" class="viewport">
        <div ref="content" class="content" :style="{ width: `${width}px`, aspectRatio: `${size?.width} / ${size?.height}` }">
          <div
            class="rotated"
            :style="{
              width: `${map.data.width * scale}px`,
              height: `${map.data.height * scale}px`,
              transform: `translate(-50%, -50%) rotate(${-map.rotation}deg)`,
            }"
          >
            <img :src="map.imageUrl" :alt="t('map.image')" decoding="async" draggable="false" @error="map.markImageFailed" />
            <MapOverlay v-if="scale" ref="overlay" :map="map.data" :scale="scale" :zoom="zoom" />
          </div>
        </div>
      </div>
      <MapMessage v-else />
    </div>
    <RoomActionBar />
  </section>
</template>

<style scoped>
.stage {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.4rem 0 0.5rem;
  background: var(--bg);
}
.row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.125rem;
}
.hint {
  flex: 1 1 auto;
  min-width: 0;
  font-size: 0.9375rem;
  font-weight: 600;
}
.pending {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.2rem 0.6rem;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent-ink);
  font-size: 0.8125rem;
  font-weight: 600;
  white-space: nowrap;
}
.pending::before {
  content: '';
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 50%;
  background: currentColor;
  animation: blink 1.4s ease-in-out infinite;
}
@keyframes blink {
  50% {
    opacity: 0.25;
  }
}
.body {
  position: relative;
  height: 36dvh;
  min-height: 13rem;
}
.viewport {
  position: absolute;
  inset: 0;
  display: flex;
  border: 1px solid var(--line);
  border-radius: var(--r);
  background: var(--map-bg);
  overflow: auto;
  overscroll-behavior: contain;
  touch-action: none;
}
.content {
  position: relative;
  flex: none;
  margin: auto;
}
.content::before {
  content: '';
  position: absolute;
  inset: 0;
  background: var(--scrim);
  pointer-events: none;
}
.rotated {
  position: absolute;
  left: 50%;
  top: 50%;
}
img {
  display: block;
  width: 100%;
  height: 100%;
}
@media (max-height: 34rem) and (orientation: landscape) {
  .stage {
    position: static;
  }
  .body {
    height: 75dvh;
  }
}
@media (min-width: 60rem) {
  .stage {
    position: static;
    min-height: 0;
    padding: 0;
  }
  .body {
    flex: 1;
    height: auto;
    min-height: 0;
  }
}
</style>
