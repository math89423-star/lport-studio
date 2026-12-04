<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position, useVueFlow } from '@vue-flow/core'
import { Plug } from 'lucide-vue-next'
import { useDebugMode } from '../composables/useDebugMode'
import { portColor, shortType, portTypeOf } from '../composables/useNodeFormatting'

interface Port {
  name: string
  type: string
  portType?: string
  description?: string
  pinnable?: boolean
  defaultPinned?: boolean
}

const props = defineProps<{
  nodeId: string
  outputs: Port[]
  pinnedOutputs: string[]
  nodeRole: string
}>()

const emit = defineEmits<{
  (e: 'toggle-output', portName: string): void
}>()

const { getEdges } = useVueFlow()
const { debugMode } = useDebugMode()

const visibleOutputs = computed<Port[]>(() => {
  return props.outputs.filter(p => {
    if (debugMode.value) return true
    if (props.pinnedOutputs.includes(p.name)) return true
    const edges = getEdges.value
    return edges.some(e => e.source === props.nodeId && e.sourceHandle === p.name)
  })
})

const hiddenPortCount = computed(() =>
  props.outputs.filter(p => !visibleOutputs.value.includes(p)).length
)

function isOutputPinned(portName: string): boolean {
  return props.pinnedOutputs.includes(portName)
}
</script>

<template>
  <div v-if="visibleOutputs.length || outputs.length">
    <!-- 输出端口分区标题 -->
    <div class="node-section-header">
      <span class="section-label">输出端口</span>
      <span class="section-count">
        {{ visibleOutputs.length }}
        <template v-if="hiddenPortCount > 0 && !debugMode"> / {{ outputs.length }}</template>
      </span>
    </div>

    <div class="node-outputs">
      <div
        v-for="port in visibleOutputs"
        :key="'out-' + port.name"
        :class="['output-row', nodeRole === 'output' ? 'output-as-input' : 'output']"
        :style="{ '--port-color': portColor(portTypeOf(port)) }"
        :title="port.description || port.name"
      >
        <Handle
          type="source"
          :position="nodeRole === 'output' ? Position.Left : Position.Right"
          :id="port.name"
          :style="{ background: portColor(portTypeOf(port)), borderColor: portColor(portTypeOf(port)) }"
          :class="nodeRole === 'output' ? 'port-handle port-handle-left' : 'port-handle port-handle-right'"
        />
        <span class="output-name">{{ port.name }}</span>
        <span class="output-type">{{ shortType(portTypeOf(port)) }}</span>
        <button
          v-if="port.pinnable !== false"
          class="output-pin-btn"
          :class="{ pinned: isOutputPinned(port.name) }"
          :title="isOutputPinned(port.name) ? '隐藏端口' : '暴露端口'"
          @click.stop="emit('toggle-output', port.name)"
        >
          <Plug :size="12" />
        </button>
      </div>
      <div v-if="hiddenPortCount > 0 && !debugMode" class="output-hidden-hint">
        {{ hiddenPortCount }} 个端口已隐藏
      </div>
    </div>
  </div>
</template>

<style scoped>
/* 分区标题（与父组件 .node-section-header 保持一致） */
.node-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 12px;
  background: var(--color-surface-muted);
  border-bottom: 1px solid var(--color-border-divider);
  border-top: 1px solid var(--color-border-divider);
}

.section-label {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--color-text-muted);
}

.section-count {
  font-size: 10px;
  font-family: 'JetBrains Mono', monospace;
  color: var(--color-text-placeholder);
  background: var(--color-surface-elevated);
  padding: 1px 6px;
  border-radius: 8px;
}

/* 输出端口列表 */
.node-outputs {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px 0;
}

.output-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 11px;
  min-height: 24px;
  padding: 4px 12px;
  position: relative;
  justify-content: flex-end;
  padding-right: 14px;
  cursor: pointer;
  border-radius: 3px;
  transition: background 0.15s;
}

.output-row:hover {
  background: var(--color-interact-hover);
}

.output-row.output-as-input {
  justify-content: flex-start;
  padding-left: 14px;
  padding-right: 12px;
}

.output-name {
  color: var(--color-text-muted);
  font-weight: 500;
  flex: 1 1 auto;
  min-width: 0;
  word-break: break-word;
  line-height: 1.35;
}

.output-type {
  font-size: 9px;
  font-family: 'JetBrains Mono', 'Courier New', monospace;
  letter-spacing: 0.05em;
  color: var(--port-color);
  opacity: 0.85;
  padding: 1px 4px;
  border-radius: 3px;
  background: var(--color-surface-muted);
  flex-shrink: 0;
  margin-top: 2px;
}

/* pin 按钮 */
.output-pin-btn {
  width: 20px;
  height: 20px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
  border: 1px solid var(--color-border-card);
  background: rgba(0, 0, 0, 0.2);
  color: var(--color-text-muted);
  cursor: pointer;
  transition: all 0.12s;
  flex-shrink: 0;
  opacity: 0;
  margin-left: auto;
}

.output-row:hover .output-pin-btn {
  opacity: 0.7;
}

.output-pin-btn:hover {
  opacity: 1 !important;
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

.output-pin-btn.pinned {
  opacity: 1;
  background: var(--color-brand-primary-soft);
  border-color: var(--color-primary-border);
  color: var(--color-brand-primary);
}

/* 隐藏计数提示 */
.output-hidden-hint {
  font-size: 9px;
  color: var(--color-text-muted);
  text-align: center;
  padding: 2px 8px;
  opacity: 0.5;
  cursor: default;
  user-select: none;
}

/* VueFlow Handle */
.port-handle {
  width: 12px !important;
  height: 12px !important;
  border-radius: 50%;
  border-width: 2px !important;
  border-style: solid !important;
  top: 50% !important;
  transform: translateY(-50%);
  transition: transform 0.15s ease, box-shadow 0.15s ease;
  cursor: crosshair;
  z-index: 3;
}

.port-handle-left { left: -6px !important; }
.port-handle-right { right: -6px !important; left: auto !important; }

.port-handle:hover {
  transform: translateY(-50%) scale(1.4);
  box-shadow: 0 0 12px currentColor;
}
</style>
