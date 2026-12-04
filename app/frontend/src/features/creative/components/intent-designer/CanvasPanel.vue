<script setup lang="ts">
import { computed } from 'vue'
import { Image, Download } from 'lucide-vue-next'
import type { StructuredIntent } from '@/core/api/copilot'
import type { WorkflowMode } from '@/stores/useIntentStore'

interface Props {
  intent: StructuredIntent | null
  mode: WorkflowMode
}

interface Emits {
  (e: 'replace-base'): void
}

const props = defineProps<Props>()
defineEmits<Emits>()

const baseImage = computed(() => props.intent?.raw_inputs?.images?.base_image || null)
const maskImage = computed(() => props.intent?.raw_inputs?.images?.mask_image || null)
const referenceImages = computed(() => props.intent?.raw_inputs?.images?.reference_images || [])

const baseDescription = computed(() =>
  baseImage.value?.metadata?.natural_language_description || ''
)

const show = computed(() => props.mode === 'img2img' || props.mode === 'inpaint')
</script>

<template>
  <div v-if="show" class="canvas-panel">
    <div class="panel-title">
      <span><Image :size="16" /> 工作台</span>
      <button
        v-if="baseImage"
        class="replace-btn"
        title="更换底图"
        @click="$emit('replace-base')"
      >更换</button>
    </div>

    <!-- 底图缩略（叠加蒙版） -->
    <div v-if="baseImage" class="canvas-thumb">
      <img :src="baseImage.url" alt="底图" />
      <img
        v-if="maskImage && mode === 'inpaint'"
        :src="maskImage.url"
        alt="蒙版"
        class="mask-overlay"
      />
    </div>
    <div v-else class="canvas-empty">
      <div class="empty-icon"><Download :size="32" /></div>
      <div class="empty-hint">尚未设置底图</div>
    </div>

    <!-- VLM 描述 -->
    <div v-if="baseDescription" class="vlm-bubble" :title="baseDescription">
      {{ baseDescription }}
    </div>

    <!-- 参考图缩略条 -->
    <div v-if="referenceImages.length > 0" class="ref-row">
      <div class="ref-row-title">参考图 · {{ referenceImages.length }}</div>
      <div class="ref-row-list">
        <div
          v-for="(img, idx) in referenceImages"
          :key="idx"
          class="ref-item"
          :title="img.vlm_description || img.role"
        >
          <img :src="img.url" :alt="img.role" />
          <span class="ref-role">{{ img.role }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.canvas-panel {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  min-height: 0;
  overflow-y: auto;
}

.panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-weight: 600;
  color: rgba(255, 255, 255, 0.7);
  letter-spacing: 0.02em;
}

.replace-btn {
  padding: 2px 8px;
  background: rgba(102, 126, 234, 0.12);
  border: 1px solid rgba(102, 126, 234, 0.3);
  color: #9ba3ff;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.replace-btn:hover {
  background: rgba(102, 126, 234, 0.22);
}

.canvas-thumb {
  position: relative;
  width: 100%;
  aspect-ratio: 1 / 1;
  border-radius: 8px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.08);
}

.canvas-thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
}

.mask-overlay {
  position: absolute;
  inset: 0;
  opacity: 0.45;
  mix-blend-mode: screen;
  pointer-events: none;
}

.canvas-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 24px 8px;
  background: rgba(255, 255, 255, 0.02);
  border: 1px dashed rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  color: rgba(255, 255, 255, 0.4);
}

.empty-icon {
  font-size: 24px;
}

.empty-hint {
  font-size: 11px;
}

.vlm-bubble {
  font-size: 11px;
  line-height: 1.5;
  color: rgba(255, 255, 255, 0.62);
  background: rgba(102, 126, 234, 0.08);
  border-left: 2px solid rgba(102, 126, 234, 0.4);
  padding: 8px 10px;
  border-radius: 4px;
  max-height: 120px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
}

.ref-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ref-row-title {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.5);
}

.ref-row-list {
  display: flex;
  gap: 6px;
  overflow-x: auto;
}

.ref-item {
  position: relative;
  flex: 0 0 48px;
  width: 48px;
  height: 48px;
  border-radius: 4px;
  overflow: hidden;
  background: rgba(0, 0, 0, 0.3);
}

.ref-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.ref-role {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  font-size: 9px;
  padding: 1px 3px;
  background: rgba(0, 0, 0, 0.7);
  color: rgba(255, 255, 255, 0.85);
  text-align: center;
  text-transform: capitalize;
}
</style>
