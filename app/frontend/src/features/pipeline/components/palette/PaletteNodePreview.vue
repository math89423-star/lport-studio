<template>
  <Teleport to="body">
    <div
      v-if="visible && node"
      class="palette-node-preview"
      :style="{ left: `${position.x}px`, top: `${position.y}px` }"
    >
      <div class="preview-header">
        <div class="preview-icon">
          <component v-if="isLucideIcon" :is="iconComponent" :size="20" />
          <span v-else>{{ node.icon }}</span>
        </div>
        <div class="preview-title">
          <div class="preview-name">{{ node.displayName }}</div>
          <div class="preview-meta">
            <span>{{ node.definition.metadata.name }}</span>
            <span v-if="node.definition.metadata.version" class="meta-version">v{{ node.definition.metadata.version }}</span>
          </div>
        </div>
      </div>

      <div v-if="node.description" class="preview-description">
        {{ node.description }}
      </div>

      <div v-if="node.definition.metadata.author" class="preview-field">
        <span class="field-label">作者</span>
        <span class="field-value">{{ node.definition.metadata.author }}</span>
      </div>

      <div v-if="node.provider" class="preview-field">
        <span class="field-label">Provider</span>
        <span class="field-value">{{ node.provider }}</span>
      </div>

      <div v-if="node.engineType" class="preview-field">
        <span class="field-label">引擎</span>
        <span class="field-value">{{ node.engineType }}</span>
      </div>

      <div v-if="node.definition.metadata.tags.length > 0" class="preview-field">
        <span class="field-label">标签</span>
        <div class="field-tags">
          <span v-for="tag in node.definition.metadata.tags" :key="tag" class="tag-chip">
            {{ tag }}
          </span>
        </div>
      </div>

      <div v-if="inputPorts.length > 0" class="preview-ports">
        <div class="ports-label">输入端口</div>
        <div class="ports-list">
          <div v-for="port in inputPorts" :key="port.name" class="port-item">
            <span class="port-dot" :style="{ backgroundColor: port.color }" />
            <span class="port-name">{{ port.name }}</span>
            <span class="port-type">({{ port.dataType }})</span>
          </div>
        </div>
      </div>

      <div v-if="outputPorts.length > 0" class="preview-ports">
        <div class="ports-label">输出端口</div>
        <div class="ports-list">
          <div v-for="port in outputPorts" :key="port.name" class="port-item">
            <span class="port-dot" :style="{ backgroundColor: port.color }" />
            <span class="port-name">{{ port.name }}</span>
            <span class="port-type">({{ port.dataType }})</span>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import * as LucideIcons from 'lucide-vue-next'
import type { PaletteNode } from '../../composables/useNodePalette'
import { TYPE_COLORS } from '../../datatypes.generated'

const visible = ref(false)
const node = ref<PaletteNode | null>(null)
const position = ref({ x: 0, y: 0 })

const isLucideIcon = computed(() => {
  if (!node.value) return false
  const icon = node.value.icon
  return icon && icon in LucideIcons
})

const iconComponent = computed(() => {
  if (isLucideIcon.value && node.value) {
    return (LucideIcons as any)[node.value.icon]
  }
  return null
})

interface PortInfo {
  name: string
  dataType: string
  color: string
}

const inputPorts = computed<PortInfo[]>(() => {
  if (!node.value) return []

  const manifest = node.value.definition.manifest
  if (manifest?.inputs) {
    return manifest.inputs.map(port => ({
      name: port.label || port.key,
      dataType: port.dataType,
      color: TYPE_COLORS[port.dataType] || TYPE_COLORS['any'],
    }))
  }

  const schema = node.value.definition.inputSchema?.properties
  if (schema) {
    return Object.entries(schema).map(([key, prop]: [string, any]) => {
      const dataType = prop.portType || prop.type || 'any'
      return {
        name: prop.title || key,
        dataType,
        color: TYPE_COLORS[dataType] || TYPE_COLORS['any'],
      }
    })
  }

  return []
})

const outputPorts = computed<PortInfo[]>(() => {
  if (!node.value) return []

  const manifest = node.value.definition.manifest
  if (manifest?.outputs) {
    return manifest.outputs.map(port => ({
      name: port.label || port.key,
      dataType: port.dataType,
      color: TYPE_COLORS[port.dataType] || TYPE_COLORS['any'],
    }))
  }

  const schema = node.value.definition.outputSchema?.properties
  if (schema) {
    return Object.entries(schema).map(([key, prop]: [string, any]) => {
      const dataType = prop.portType || prop.type || 'any'
      return {
        name: prop.title || key,
        dataType,
        color: TYPE_COLORS[dataType] || TYPE_COLORS['any'],
      }
    })
  }

  return []
})

const show = (targetNode: PaletteNode, event: MouseEvent) => {
  node.value = targetNode

  const offsetX = 20
  const offsetY = -20
  let x = event.clientX + offsetX
  let y = event.clientY + offsetY

  const maxX = window.innerWidth - 320
  const maxY = window.innerHeight - 400
  if (x > maxX) x = event.clientX - 320 - offsetX
  if (y > maxY) y = maxY

  position.value = { x, y }
  visible.value = true
}

const hide = () => {
  visible.value = false
}

defineExpose({ show, hide })
</script>

<style scoped>
.palette-node-preview {
  position: fixed;
  z-index: 9999;
  width: 300px;
  max-height: 500px;
  overflow-y: auto;
  background: var(--color-bg-glass);
  backdrop-filter: blur(var(--blur-lg));
  border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-2xl);
  padding: var(--spacing-4);
  animation: fadeIn 0.15s ease-out;
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(-8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.preview-header {
  display: flex;
  gap: var(--spacing-3);
  margin-bottom: var(--spacing-3);
  padding-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
}

.preview-icon {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-brand-primary-soft);
  border-radius: var(--radius-md);
  color: var(--color-primary-500);
}

.preview-title {
  flex: 1;
  min-width: 0;
}

.preview-name {
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--spacing-1);
}

.preview-meta {
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  display: flex;
  gap: var(--spacing-2);
  align-items: center;
}

.meta-version {
  padding: 2px var(--spacing-2);
  background: rgba(255, 255, 255, 0.05);
  border-radius: var(--radius-sm);
  font-family: var(--font-family-mono);
}

.preview-description {
  font-size: var(--font-size-sm);
  color: var(--color-text-tertiary);
  line-height: 1.5;
  margin-bottom: var(--spacing-3);
}

.preview-field {
  display: flex;
  gap: var(--spacing-2);
  margin-bottom: var(--spacing-2);
  font-size: var(--font-size-sm);
}

.field-label {
  color: var(--color-text-quaternary);
  min-width: 60px;
  flex-shrink: 0;
}

.field-value {
  color: var(--color-text-secondary);
  flex: 1;
}

.field-tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--spacing-1);
  flex: 1;
}

.tag-chip {
  padding: 2px var(--spacing-2);
  background: rgba(255, 255, 255, 0.05);
  border-radius: var(--radius-sm);
  font-size: var(--font-size-xs);
  color: var(--color-text-tertiary);
}

.preview-ports {
  margin-top: var(--spacing-3);
  padding-top: var(--spacing-3);
  border-top: 1px solid var(--color-border-secondary);
}

.ports-label {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-quaternary);
  text-transform: uppercase;
  letter-spacing: var(--letter-spacing-wide);
  margin-bottom: var(--spacing-2);
}

.ports-list {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
}

.port-item {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  font-size: var(--font-size-sm);
}

.port-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.port-name {
  color: var(--color-text-secondary);
  flex: 1;
}

.port-type {
  color: var(--color-text-quaternary);
  font-family: var(--font-family-mono);
  font-size: var(--font-size-xs);
}

.palette-node-preview::-webkit-scrollbar {
  width: 4px;
}

.palette-node-preview::-webkit-scrollbar-thumb {
  background: var(--color-brand-primary-soft);
  border-radius: var(--radius-sm);
}
</style>
