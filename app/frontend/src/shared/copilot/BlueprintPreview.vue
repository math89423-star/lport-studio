<!-- shared/copilot/BlueprintPreview.vue — 拓扑变更预览卡片 -->
<script setup lang="ts">
import { computed } from 'vue'
import { Plus, X, ArrowRight, Circle, CircleDot, Check, Trash2 } from 'lucide-vue-next'
import type { BlueprintBlock, BlueprintMutations } from './types'

interface Props {
  blueprint: BlueprintBlock
}

interface Emits {
  (e: 'confirm', mutations: BlueprintMutations): void
  (e: 'reject'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const m = computed(() => props.blueprint.mutations)

const hasModifications = computed(() => {
  const mods = m.value.modify_inputs
  return mods && Object.keys(mods).length > 0
})

const modificationCount = computed(() => {
  const mods = m.value.modify_inputs
  if (!mods) return 0
  return Object.values(mods).reduce((sum, params) => sum + Object.keys(params).length, 0)
})

const hasContent = computed(() => {
  return (
    (m.value.add_nodes?.length ?? 0) > 0 ||
    (m.value.remove_nodes?.length ?? 0) > 0 ||
    (m.value.add_edges?.length ?? 0) > 0 ||
    (m.value.remove_edges?.length ?? 0) > 0 ||
    (m.value.set_breakpoints?.length ?? 0) > 0 ||
    (m.value.clear_breakpoints?.length ?? 0) > 0 ||
    hasModifications.value
  )
})
</script>

<template>
  <div v-if="hasContent" class="blueprint-preview">
    <!-- 摘要 + 置信度 -->
    <div class="blueprint-header">
      <span class="blueprint-summary">{{ blueprint.summary }}</span>
      <span v-if="blueprint.confidence != null" class="blueprint-confidence">
        置信度 {{ (blueprint.confidence * 100).toFixed(0) }}%
      </span>
    </div>

    <!-- 添加节点 -->
    <div v-if="m.add_nodes?.length" class="blueprint-section">
      <div class="section-title">添加节点 ({{ m.add_nodes.length }})</div>
      <div v-for="(node, i) in m.add_nodes" :key="`add-${i}`" class="blueprint-item add">
        <Plus :size="14" />
        <span class="node-type">{{ node.type }}</span>
        <span v-if="node.label" class="node-label">{{ node.label }}</span>
      </div>
    </div>

    <!-- 删除节点 -->
    <div v-if="m.remove_nodes?.length" class="blueprint-section">
      <div class="section-title">移除节点 ({{ m.remove_nodes.length }})</div>
      <div v-for="nid in m.remove_nodes" :key="`rm-${nid}`" class="blueprint-item remove">
        <X :size="14" />
        <span class="node-id">{{ nid }}</span>
      </div>
    </div>

    <!-- 添加连线 -->
    <div v-if="m.add_edges?.length" class="blueprint-section">
      <div class="section-title">连接节点 ({{ m.add_edges.length }})</div>
      <div v-for="(edge, i) in m.add_edges" :key="`edge-${i}`" class="blueprint-item connect">
        <ArrowRight :size="14" />
        <span class="edge-source">{{ edge.source }}</span>
        <span class="edge-arrow">→</span>
        <span class="edge-target">{{ edge.target }}</span>
      </div>
    </div>

    <!-- 删除连线 -->
    <div v-if="m.remove_edges?.length" class="blueprint-section">
      <div class="section-title">移除连线 ({{ m.remove_edges.length }})</div>
      <div v-for="eid in m.remove_edges" :key="`rme-${eid}`" class="blueprint-item remove-edge">
        <Trash2 :size="14" />
        <span class="edge-id">{{ eid }}</span>
      </div>
    </div>

    <!-- 参数修改 -->
    <div v-if="hasModifications" class="blueprint-section">
      <div class="section-title">参数修改 ({{ modificationCount }})</div>
      <div v-for="(params, nodeId) in m.modify_inputs" :key="`mod-${nodeId}`" class="blueprint-item modify">
        <span class="mod-node">{{ nodeId }}</span>
        <div class="mod-params">
          <span v-for="(val, key) in params" :key="key" class="mod-param">
            {{ key }} = {{ val }}
          </span>
        </div>
      </div>
    </div>

    <!-- 断点设置 -->
    <div v-if="m.set_breakpoints?.length" class="blueprint-section">
      <div class="section-title">设置断点 ({{ m.set_breakpoints.length }})</div>
      <div v-for="nid in m.set_breakpoints" :key="`bp-${nid}`" class="blueprint-item breakpoint-set">
        <CircleDot :size="14" />
        <span class="node-id">{{ nid }}</span>
      </div>
    </div>

    <!-- 取消断点 -->
    <div v-if="m.clear_breakpoints?.length" class="blueprint-section">
      <div class="section-title">取消断点 ({{ m.clear_breakpoints.length }})</div>
      <div v-for="nid in m.clear_breakpoints" :key="`cbp-${nid}`" class="blueprint-item breakpoint-clear">
        <Circle :size="14" />
        <span class="node-id">{{ nid }}</span>
      </div>
    </div>

    <!-- 操作按钮 -->
    <div class="blueprint-actions">
      <button class="btn-confirm" @click="emit('confirm', m)">应用变更</button>
      <button class="btn-reject" @click="emit('reject')">拒绝</button>
    </div>
  </div>
</template>

<style scoped>
.blueprint-preview {
  margin-top: 12px;
  border: 1px solid var(--color-border-secondary);
  border-radius: 8px;
  padding: 12px;
  background: var(--color-bg-elevated);
  font-size: 13px;
}

.blueprint-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.blueprint-summary {
  font-weight: 600;
  color: var(--color-text-primary);
}

.blueprint-confidence {
  font-size: 11px;
  color: var(--color-text-tertiary);
  background: var(--color-bg-secondary);
  padding: 2px 6px;
  border-radius: 4px;
}

.blueprint-section {
  margin-bottom: 8px;
}

.section-title {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  color: var(--color-text-tertiary);
  margin-bottom: 4px;
}

.blueprint-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 12px;
  margin-bottom: 2px;
}

.blueprint-item.add {
  color: var(--color-success, #22c55e);
  background: color-mix(in srgb, var(--color-success, #22c55e) 8%, transparent);
}

.blueprint-item.remove,
.blueprint-item.remove-edge {
  color: var(--color-error, #ef4444);
  background: color-mix(in srgb, var(--color-error, #ef4444) 8%, transparent);
}

.blueprint-item.connect {
  color: var(--color-brand-primary);
  background: color-mix(in srgb, var(--color-brand-primary) 8%, transparent);
}

.blueprint-item.modify {
  color: var(--color-text-secondary);
  background: var(--color-bg-secondary);
  flex-direction: column;
  align-items: flex-start;
}

.blueprint-item.breakpoint-set {
  color: #ef4444;
  background: color-mix(in srgb, #ef4444 8%, transparent);
}

.blueprint-item.breakpoint-clear {
  color: var(--color-text-tertiary);
  background: var(--color-bg-secondary);
}

.mod-node {
  font-weight: 600;
  font-size: 11px;
  color: var(--color-text-secondary);
}

.mod-params {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 2px;
}

.mod-param {
  font-size: 11px;
  padding: 1px 4px;
  background: var(--color-bg-tertiary);
  border-radius: 3px;
  color: var(--color-text-secondary);
  font-family: monospace;
}

.edge-arrow {
  color: var(--color-text-tertiary);
}

.blueprint-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border-secondary);
}

.btn-confirm,
.btn-reject {
  padding: 5px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  border: none;
  transition: opacity 0.15s;
}

.btn-confirm {
  background: var(--color-brand-primary);
  color: #fff;
}

.btn-confirm:hover {
  opacity: 0.85;
}

.btn-reject {
  background: var(--color-bg-secondary);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border-secondary);
}

.btn-reject:hover {
  background: var(--color-bg-tertiary);
}
</style>
