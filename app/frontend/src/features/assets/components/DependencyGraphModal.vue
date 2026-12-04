<!-- features/assets/components/DependencyGraphModal.vue -->
<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="isOpen"
        class="fixed inset-0 z-50 flex items-center justify-center p-4"
        @click.self="handleClose"
      >
        <!-- 背景遮罩 -->
        <div class="absolute inset-0 bg-black/80 backdrop-blur-xs" @click="handleClose"></div>

        <!-- 模态框内容 -->
        <div class="relative w-full max-w-4xl bg-gray-900 rounded-lg shadow-2xl border border-cyan-500/30 overflow-hidden">
          <!-- 头部 -->
          <div class="bg-gray-900/95 backdrop-blur-xs border-b border-cyan-500/30 p-6">
            <div class="flex items-center justify-between">
              <div>
                <h2 class="text-2xl font-bold text-white flex items-center gap-2">
                  <component :is="Link" :size="24" class="text-cyan-400" />
                  <span>依赖关系图</span>
                </h2>
                <p class="text-sm text-gray-400 mt-1">双向依赖关系可视化</p>
              </div>
              <button
                @click="handleClose"
                class="p-2 hover:bg-gray-800 rounded-lg transition-colors"
                title="关闭"
              >
                <component :is="X" :size="24" class="text-gray-400 hover:text-white" />
              </button>
            </div>
          </div>

          <!-- 图表区域 -->
          <div class="p-6">
            <!-- 加载状态 -->
            <div v-if="loading" class="text-center py-12">
              <div class="inline-block animate-spin rounded-full h-16 w-16 border-4 border-cyan-500 border-t-transparent"></div>
              <p class="text-gray-400 mt-4">加载依赖关系...</p>
            </div>

            <!-- 错误状态 -->
            <div v-else-if="error" class="bg-red-500/10 border border-red-500/30 rounded-lg p-8 text-center">
              <component :is="AlertTriangle" :size="64" class="mx-auto mb-4 text-red-400" />
              <h3 class="text-xl font-bold text-red-400 mb-2">加载失败</h3>
              <p class="text-gray-400">{{ error }}</p>
            </div>

            <!-- 图表内容 -->
            <div v-else-if="graph.nodes.length > 0" class="space-y-4">
              <!-- 简化的依赖关系展示 -->
              <div class="bg-gray-800/50 rounded-lg p-6">
                <!-- 中心节点 -->
                <div class="flex justify-center mb-8">
                  <div
                    :class="[
                      'px-6 py-4 rounded-lg border-2',
                      selectedNode === assetId
                        ? 'bg-cyan-500/20 border-cyan-500'
                        : 'bg-gray-700 border-gray-600'
                    ]"
                  >
                    <div class="text-center">
                      <div class="mb-2 flex justify-center">
                        <component :is="getCenterNodeIcon()" :size="28" class="text-cyan-400" />
                      </div>
                      <div class="text-white font-bold">{{ getCenterNodeName() }}</div>
                      <div class="text-xs text-gray-400 mt-1">{{ getCenterNodeType() }}</div>
                    </div>
                  </div>
                </div>

                <!-- 依赖节点 -->
                <div v-if="getDependencyNodes().length > 0" class="space-y-4">
                  <h4 class="text-sm font-bold text-cyan-400 flex items-center gap-2">
                    <component :is="ArrowDown" :size="14" />
                    <span>依赖的资产</span>
                  </h4>
                  <div class="grid grid-cols-2 md:grid-cols-3 gap-3">
                    <div
                      v-for="node in getDependencyNodes()"
                      :key="node.id"
                      class="bg-gray-700/50 rounded-lg p-3 border border-gray-600 hover:border-cyan-500/50 transition-colors"
                    >
                      <div class="mb-1 flex justify-center">
                        <component :is="getNodeIcon(node)" :size="20" class="text-cyan-400" />
                      </div>
                      <div class="text-sm text-white font-bold truncate">{{ node.name }}</div>
                      <div class="text-xs text-gray-400">{{ getNodeTypeLabel(node) }}</div>
                    </div>
                  </div>
                </div>

                <!-- 被使用节点 -->
                <div v-if="getUsedByNodes().length > 0" class="space-y-4 mt-6">
                  <h4 class="text-sm font-bold text-cyan-400 flex items-center gap-2">
                    <component :is="ArrowUp" :size="14" />
                    <span>被以下使用</span>
                  </h4>
                  <div class="grid grid-cols-2 md:grid-cols-3 gap-3">
                    <div
                      v-for="node in getUsedByNodes()"
                      :key="node.id"
                      class="bg-gray-700/50 rounded-lg p-3 border border-gray-600 hover:border-cyan-500/50 transition-colors"
                    >
                      <div class="mb-1 flex justify-center">
                        <component :is="getNodeIcon(node)" :size="20" class="text-cyan-400" />
                      </div>
                      <div class="text-sm text-white font-bold truncate">{{ node.name }}</div>
                      <div class="text-xs text-gray-400">{{ getNodeTypeLabel(node) }}</div>
                    </div>
                  </div>
                </div>

                <!-- 无依赖提示 -->
                <div
                  v-if="getDependencyNodes().length === 0 && getUsedByNodes().length === 0"
                  class="text-center py-8 text-gray-500"
                >
                  <component :is="Link" :size="40" class="mx-auto mb-2" />
                  <p>暂无依赖关系</p>
                </div>
              </div>
            </div>

            <!-- 空状态 -->
            <div v-else class="text-center py-12 text-gray-500">
              <component :is="Package" :size="64" class="mx-auto mb-4" />
              <p>暂无数据</p>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import type { DependencyGraph, DependencyNode } from '../types'
import { Link, X, AlertTriangle, ArrowDown, ArrowUp, Package, FileText } from '@/components/icons'
import { getAssetTypeIcon, ASSET_TYPE_ICON_FALLBACK } from '../constants'

const props = defineProps<{
  isOpen: boolean
  assetId: string | null
  graph: DependencyGraph
  loading: boolean
  error: string | null
  selectedNode: string | null
}>()

const emit = defineEmits<{
  'close': []
}>()

// 获取中心节点
const getCenterNode = () => {
  return props.graph.nodes.find(n => n.id === props.assetId)
}

// 获取中心节点图标
const getCenterNodeIcon = () => {
  const node = getCenterNode()
  return node ? getAssetTypeIcon(node.assetType || node.type) : ASSET_TYPE_ICON_FALLBACK
}

// 获取中心节点名称
const getCenterNodeName = () => {
  const node = getCenterNode()
  return node?.name || '未知'
}

// 获取中心节点类型
const getCenterNodeType = () => {
  const node = getCenterNode()
  if (!node) return ''
  return node.type === 'asset' ? '资产' : '模板'
}

// 获取依赖节点（当前节点依赖的）
const getDependencyNodes = (): DependencyNode[] => {
  const edges = props.graph.edges.filter(e => e.source === props.assetId && e.type === 'uses')
  return edges.map(e => props.graph.nodes.find(n => n.id === e.target)).filter((n): n is DependencyNode => n != null)
}

// 获取被使用节点（使用当前节点的）
const getUsedByNodes = (): DependencyNode[] => {
  const edges = props.graph.edges.filter(e => e.target === props.assetId && e.type === 'uses')
  return edges.map(e => props.graph.nodes.find(n => n.id === e.source)).filter((n): n is DependencyNode => n != null)
}

// 获取节点图标
const getNodeIcon = (node: any) => {
  const type = node.assetType || node.type
  return type === 'template' ? FileText : getAssetTypeIcon(type)
}

// 获取节点类型标签
const getNodeTypeLabel = (node: any) => {
  if (node.type === 'template') return '模板'

  const labels: Record<string, string> = {
    checkpoint: '大模型',
    lora: 'LoRA',
    vae: 'VAE',
    controlnet: 'ControlNet',
    upscaler: '放大模型',
    embedding: 'Embedding',
    custom_node: '自定义节点'
  }
  return labels[node.assetType] || '资产'
}

// 关闭模态框
const handleClose = () => {
  emit('close')
}
</script>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.3s ease;
}

.modal-enter-active > div:last-child,
.modal-leave-active > div:last-child {
  transition: transform 0.3s ease, opacity 0.3s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from > div:last-child,
.modal-leave-to > div:last-child {
  transform: scale(0.9);
  opacity: 0;
}
</style>
