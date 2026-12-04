<!-- features/assets/components/CustomNodesPanel.vue -->
<template>
  <div class="custom-nodes-panel">
    <div class="flex gap-6">
      <!-- 左侧：插件统计 -->
      <aside class="w-80 shrink-0 space-y-4">
        <div class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-4">
          <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
            <component :is="BarChart" :size="18" />
            <span>插件统计</span>
          </h3>

          <div class="space-y-3">
            <div class="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg">
              <div class="flex items-center gap-2">
                <component :is="Puzzle" :size="24" class="text-cyan-400" />
                <span class="text-sm text-gray-400">已安装插件</span>
              </div>
              <span class="text-xl font-bold text-cyan-400">{{ installedNodes.length }}</span>
            </div>

            <div class="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg">
              <div class="flex items-center gap-2">
                <component :is="CheckCircle" :size="24" class="text-green-400" />
                <span class="text-sm text-gray-400">已启用</span>
              </div>
              <span class="text-xl font-bold text-green-400">{{ enabledCount }}</span>
            </div>

            <div class="flex items-center justify-between p-3 bg-gray-800/50 rounded-lg">
              <div class="flex items-center gap-2">
                <component :is="AlertTriangle" :size="24" class="text-yellow-400" />
                <span class="text-sm text-gray-400">有问题</span>
              </div>
              <span class="text-xl font-bold text-yellow-400">{{ errorCount }}</span>
            </div>
          </div>
        </div>

        <!-- 筛选器 -->
        <div class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-4">
          <h3 class="text-sm font-bold text-cyan-400 mb-3">筛选状态</h3>
          <div class="space-y-2">
            <label class="flex items-center gap-2 cursor-pointer">
              <input
                v-model="filters.showEnabled"
                type="checkbox"
                class="w-4 h-4 rounded border-gray-600 text-cyan-500 focus:ring-cyan-500"
              />
              <span class="text-sm text-gray-300">显示已启用</span>
            </label>
            <label class="flex items-center gap-2 cursor-pointer">
              <input
                v-model="filters.showDisabled"
                type="checkbox"
                class="w-4 h-4 rounded border-gray-600 text-cyan-500 focus:ring-cyan-500"
              />
              <span class="text-sm text-gray-300">显示已禁用</span>
            </label>
            <label class="flex items-center gap-2 cursor-pointer">
              <input
                v-model="filters.showError"
                type="checkbox"
                class="w-4 h-4 rounded border-gray-600 text-cyan-500 focus:ring-cyan-500"
              />
              <span class="text-sm text-gray-300">显示有问题</span>
            </label>
          </div>
        </div>

        <!-- 搜索框 -->
        <div class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-4">
          <h3 class="text-sm font-bold text-cyan-400 mb-3">搜索插件</h3>
          <input
            v-model="searchQuery"
            type="text"
            placeholder="输入插件名称..."
            class="w-full px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
          />
        </div>
      </aside>

      <!-- 右侧：插件列表 -->
      <main class="flex-1">
        <!-- 加载状态 -->
        <div v-if="loading" class="space-y-3">
          <div
            v-for="i in 5"
            :key="i"
            class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-4 animate-pulse"
          >
            <div class="flex items-center gap-4">
              <div class="w-12 h-12 bg-gray-800 rounded-lg"></div>
              <div class="flex-1 space-y-2">
                <div class="h-4 bg-gray-800 rounded w-1/3"></div>
                <div class="h-3 bg-gray-800 rounded w-2/3"></div>
              </div>
              <div class="w-20 h-8 bg-gray-800 rounded"></div>
            </div>
          </div>
        </div>

        <!-- 错误状态 -->
        <div v-else-if="error" class="bg-red-500/10 border border-red-500/30 rounded-lg p-8 text-center">
          <component :is="AlertTriangle" :size="64" class="mx-auto mb-4 text-red-400" />
          <h3 class="text-xl font-bold text-red-400 mb-2">加载失败</h3>
          <p class="text-gray-400 mb-4">{{ error }}</p>
          <button
            @click="fetchNodes"
            class="px-6 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-md transition-colors"
          >
            重试
          </button>
        </div>

        <!-- 空状态 -->
        <div v-else-if="filteredNodes.length === 0" class="bg-gray-900/50 border border-cyan-500/20 rounded-lg p-12 text-center">
          <component :is="Package" :size="64" class="mx-auto mb-4 text-gray-500" />
          <h3 class="text-xl font-bold text-white mb-2">没有找到插件</h3>
          <p class="text-gray-400 mb-4">尝试调整筛选条件或搜索关键词</p>
          <button
            @click="clearAllFilters"
            class="px-6 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-md transition-colors"
          >
            重置筛选
          </button>
        </div>

        <!-- 插件列表 -->
        <div v-else class="space-y-3">
          <CustomNodeCard
            v-for="node in filteredNodes"
            :key="node.id"
            :node="node"
            @toggle-enable="handleToggleEnable"
            @view-details="handleViewDetails"
            @uninstall="handleUninstall"
          />
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useNotify } from '@/composables/useNotify'
import CustomNodeCard from './CustomNodeCard.vue'
import { BarChart, Puzzle, CheckCircle, AlertTriangle, Package } from '@/components/icons'
import axios from 'axios'

const notify = useNotify()
const props = defineProps<{
  probeId: string
  loading: boolean
  error: string | null
}>()

const emit = defineEmits<{
  'stats-update': [stats: any]
}>()

// 搜索关键词
const searchQuery = ref('')

// 筛选器
const filters = ref({
  showEnabled: true,
  showDisabled: true,
  showError: true
})

// 插件数据
const installedNodes = ref<any[]>([])

// 已启用数量
const enabledCount = computed(() => {
  return installedNodes.value.filter(n => n.enabled && !n.hasError).length
})

// 有问题数量
const errorCount = computed(() => {
  return installedNodes.value.filter(n => n.hasError).length
})

// 过滤后的插件列表
const filteredNodes = computed(() => {
  let result = installedNodes.value

  // 按状态筛选
  result = result.filter(node => {
    if (node.hasError) return filters.value.showError
    if (node.enabled) return filters.value.showEnabled
    return filters.value.showDisabled
  })

  // 按搜索关键词筛选
  if (searchQuery.value.trim()) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(n =>
      n.name.toLowerCase().includes(query) ||
      n.description?.toLowerCase().includes(query)
    )
  }

  return result
})

// 清除所有筛选
const clearAllFilters = () => {
  filters.value = {
    showEnabled: true,
    showDisabled: true,
    showError: true
  }
  searchQuery.value = ''
}

// 获取插件列表
const fetchNodes = async () => {
  try {
    const params: any = {}
    if (props.probeId) {
      params.gpu_id = props.probeId
    }

    const res = await axios.get('/api/assets/custom_nodes', { params })

    if (res.data.message === 'success') {
      const nodesData = res.data.data

      // 将后端返回的插件数据转换为前端格式
      const nodesList: any[] = []
      let idCounter = 1

      if (Array.isArray(nodesData)) {
        nodesData.forEach((nodePath: string) => {
          const nodeName = nodePath.split('/').pop() || nodePath.split('\\').pop() || nodePath
          nodesList.push({
            id: String(idCounter++),
            name: nodeName,
            description: '',
            author: '',
            version: '',
            enabled: true,
            hasError: false,
            path: nodePath
          })
        })
      }

      installedNodes.value = nodesList

      // 更新统计信息
      emit('stats-update', {
        total: installedNodes.value.length,
        installed: installedNodes.value.length
      })
    }
  } catch (err) {
    console.error('Failed to fetch custom nodes:', err)
  }
}

// 切换启用/禁用
const handleToggleEnable = async (nodeId: string) => {
  const node = installedNodes.value.find(n => n.id === nodeId)
  if (node) {
    node.enabled = !node.enabled
    console.log('切换插件状态:', nodeId, node.enabled)
    // TODO: 调用 API
  }
}

// 查看详情
const handleViewDetails = (nodeId: string) => {
  console.log('查看插件详情:', nodeId)
  // TODO: 打开详情模态框
}

// 卸载插件
const handleUninstall = async (nodeId: string) => {
  if (!(await notify.confirmDelete('这个插件'))) return
  console.log('卸载插件:', nodeId)
  // TODO: 调用卸载 API
}

// 监听探针变化
watch(() => props.probeId, () => {
  fetchNodes()
})

// 初始化
onMounted(() => {
  fetchNodes()
})

defineExpose({ fetchNodes })
</script>
