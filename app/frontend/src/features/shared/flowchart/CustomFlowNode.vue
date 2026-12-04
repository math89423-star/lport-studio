<!-- shared/flowchart/CustomFlowNode.vue — reusable workflow topology node -->

<script setup lang="ts">
import { Handle, Position } from '@vue-flow/core'
import { computed } from 'vue'

interface Props {
  data: {
    label: string
    nodeId: string
    classType: string
    icon: string
    hasExposedParams: boolean
    allParamsHidden?: boolean
  }
  selected?: boolean
}

const props = defineProps<Props>()

const nodeColor = computed(() => {
  if (props.data.allParamsHidden) {
    return '#666666'
  }

  if (!props.data.hasExposedParams) {
    return '#666666'
  }

  const classType = props.data.classType
  if (classType.includes('Checkpoint') || classType.includes('Loader')) return '#4a90e2'
  if (classType.includes('CLIP') || classType.includes('Text')) return '#9b59b6'
  if (classType.includes('Sampler') || classType.includes('KSampler')) return '#e74c3c'
  if (classType.includes('VAE')) return '#f39c12'
  if (classType.includes('Image')) return '#1abc9c'
  if (classType.includes('Save')) return '#27ae60'
  if (classType.includes('Lora') || classType.includes('LoRA')) return '#e67e22'
  if (classType.includes('ControlNet')) return '#8e44ad'
  if (classType.includes('Upscale')) return '#16a085'
  return '#34495e'
})
</script>

<template>
  <div :class="['custom-node', {
    selected,
    'has-exposed': data.hasExposedParams && !data.allParamsHidden,
    'no-exposed': !data.hasExposedParams,
    'all-hidden': data.allParamsHidden
  }]">
    <Handle type="target" :position="Position.Left" class="node-handle" />
    <div class="node-header">
      <span class="node-icon">{{ data.icon }}</span>
      <span class="node-title">{{ data.label }}</span>
    </div>
    <div class="node-footer">
      <span class="node-id">#{{ data.nodeId }}</span>
      <span v-if="data.hasExposedParams && !data.allParamsHidden" class="exposed-badge">●</span>
      <span v-if="data.allParamsHidden" class="hidden-badge">👁️‍🗨️</span>
    </div>
    <Handle type="source" :position="Position.Right" class="node-handle" />
  </div>
</template>

<style scoped>
.custom-node {
  background: linear-gradient(135deg, rgba(30, 30, 40, 0.95), rgba(20, 20, 30, 0.95));
  border: 1px solid rgba(100, 100, 120, 0.4);
  border-radius: 8px;
  padding: 10px 14px;
  min-width: 160px;
  max-width: 200px;
  transition: all 0.2s ease;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
}

.custom-node:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
  border-color: var(--color-brand-primary);
}

.custom-node.selected {
  border-color: var(--color-brand-primary);
  box-shadow: 0 0 0 2px var(--color-brand-primary-soft);
}

.custom-node.has-exposed {
  border-color: v-bind(nodeColor);
  border-width: 2px;
  box-shadow: 0 4px 12px v-bind('nodeColor + "44"');
}

.custom-node.no-exposed {
  opacity: 0.5;
  border-color: rgba(100, 100, 100, 0.4);
}

.custom-node.no-exposed:hover {
  opacity: 0.7;
}

.custom-node.all-hidden {
  opacity: 0.6;
  border-color: rgba(150, 150, 150, 0.4);
  background: linear-gradient(135deg, rgba(50, 50, 50, 0.95), rgba(40, 40, 40, 0.95));
}

.custom-node.all-hidden:hover {
  opacity: 0.8;
  border-color: rgba(150, 150, 150, 0.6);
}

.custom-node.all-hidden .node-title {
  color: #999;
}

.node-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.node-icon {
  font-size: 18px;
  flex-shrink: 0;
}

.node-title {
  font-size: 13px;
  font-weight: 600;
  color: #fff;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

.node-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.node-id {
  font-size: 11px;
  color: #888;
  font-family: 'Courier New', monospace;
}

.exposed-badge {
  color: v-bind(nodeColor);
  font-size: 14px;
  animation: pulse 2s ease-in-out infinite;
}

.hidden-badge {
  color: #999;
  font-size: 12px;
  opacity: 0.8;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.node-handle {
  width: 10px;
  height: 10px;
  background: var(--color-brand-primary);
  border: 2px solid var(--color-brand-primary);
  transition: all 0.2s ease;
}

.node-handle:hover {
  background: var(--color-brand-primary);
  transform: scale(1.3);
}
</style>
