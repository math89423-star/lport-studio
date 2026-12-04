<!-- features/assets/AssetsView.vue -->
<template>
  <div class="assets-view">
    <!-- 头部（统一 PageHeader） -->
    <div class="px-8 pt-5">
      <PageHeader :icon="Archive" title="资源管理" subtitle="本地模型、插件与云端 API 的统一台账">
        <template #actions>
          <div v-if="resourceMode === 'local'" class="flex items-center gap-4">
            <button
              @click="refreshAssets"
              :disabled="refreshing"
              class="ph-btn ph-btn-primary"
            >
              <component :is="RefreshCw" :size="16" :class="{ 'animate-spin': refreshing }" />
              {{ refreshing ? '刷新中...' : '刷新资产' }}
            </button>
            <label class="text-sm tx-muted">选择 Server 实例:</label>
            <div class="probe-dropdown">
              <button @click="toggleProbeDropdown" class="probe-dropdown-trigger">
                <span>{{ selectedProbeLabel }}</span>
                <ChevronDown :size="14" class="dropdown-arrow" :class="{ open: probeDropdownOpen }" />
              </button>
              <div v-if="probeDropdownOpen" class="probe-dropdown-backdrop" @click="probeDropdownOpen = false"></div>
              <div v-if="probeDropdownOpen" class="probe-dropdown-menu">
                <button
                  @click="selectProbe('')"
                  :class="['probe-option', { active: selectedProbeId === '' }]"
                >
                  <Circle :size="10" class="status-dot status-all" />
                  <span>全部节点</span>
                </button>
                <button
                  v-for="probe in availableProbes"
                  :key="probe.id"
                  @click="selectProbe(probe.id)"
                  :class="['probe-option', { active: selectedProbeId === probe.id }]"
                >
                  <CheckCircle2 v-if="probe.isOnline" :size="14" class="status-icon-online" />
                  <XCircle v-else :size="14" class="status-icon-offline" />
                  <span>{{ probe.name }}</span>
                </button>
              </div>
            </div>
          </div>
        </template>
      </PageHeader>
    </div>
    <!-- 本地 / 云端 顶层切换 -->
    <div class="px-8 pt-4">
      <div class="mode-switch">
        <button
          class="mode-btn"
          :class="{ active: resourceMode === 'local' }"
          @click="resourceMode = 'local'"
        >
          <HardDrive :size="16" />
          <span>本地资源</span>
          <span v-if="modelStats.total + nodeStats.total > 0" class="mode-count">
            {{ modelStats.total + nodeStats.total }}
          </span>
        </button>
        <button
          class="mode-btn"
          :class="{ active: resourceMode === 'cloud' }"
          @click="resourceMode = 'cloud'"
        >
          <Cloud :size="16" />
          <span>云端资源</span>
          <span v-if="cloudStats.total > 0" class="mode-count">{{ cloudStats.total }}</span>
        </button>
      </div>
    </div>

    <template v-if="resourceMode === 'local'">
      <!-- 本地资源子 Tab：模型 / 插件 -->
      <div class="px-8">
        <div class="flex items-center gap-2 border-b border-default">
          <button
            @click="activeTab = 'models'"
            :class="[
              'px-6 py-3 font-bold transition-all relative',
              activeTab === 'models' ? 'tx-brand' : 'tx-dim'
            ]"
          >
            <span class="flex items-center gap-2">
              <component :is="Package" :size="16" />
              <span>Models 模型</span>
              <span v-if="modelStats.total > 0" class="text-xs px-2 py-0.5 rounded-full bg-brand-subtle tx-brand">
                {{ modelStats.total }}
              </span>
            </span>
            <div
              v-if="activeTab === 'models'"
              class="tab-underline"
            ></div>
          </button>

          <button
            @click="activeTab = 'nodes'"
            :class="[
              'px-6 py-3 font-bold transition-all relative',
              activeTab === 'nodes' ? 'tx-brand' : 'tx-dim'
            ]"
          >
            <span class="flex items-center gap-2">
              <component :is="Puzzle" :size="16" />
              <span>Custom Nodes 插件</span>
              <span v-if="nodeStats.total > 0" class="text-xs px-2 py-0.5 rounded-full bg-brand-subtle tx-brand">
                {{ nodeStats.total }}
              </span>
            </span>
            <div
              v-if="activeTab === 'nodes'"
              class="tab-underline"
            ></div>
          </button>
        </div>
      </div>

      <!-- 本地资源主内容区 -->
      <div class="px-8 py-6">
        <ModelsPanel
          v-if="activeTab === 'models'"
          ref="modelsPanelRef"
          :probe-id="selectedProbeId"
          :loading="loading"
          :error="error"
          @stats-update="updateModelStats"
        />

        <CustomNodesPanel
          v-if="activeTab === 'nodes'"
          ref="customNodesPanelRef"
          :probe-id="selectedProbeId"
          :loading="loading"
          :error="error"
          @stats-update="updateNodeStats"
        />
      </div>
    </template>

    <!-- 云端资源主内容区 -->
    <div v-else class="px-8 py-6">
      <CloudResourcesPanel @stats-update="updateCloudStats" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onActivated, onMounted, computed } from 'vue'

defineOptions({ name: 'AssetsView' })
import PageHeader from '@/components/layout/PageHeader.vue'
import ModelsPanel from './components/ModelsPanel.vue'
import CustomNodesPanel from './components/CustomNodesPanel.vue'
import CloudResourcesPanel from './components/CloudResourcesPanel.vue'
import axios from 'axios'
import { useRoute } from 'vue-router'
import { useNotify } from '@/composables/useNotify'
import { Archive, RefreshCw, Package, Puzzle, Circle, HardDrive, Cloud, CheckCircle2, XCircle, ChevronDown } from 'lucide-vue-next'

const notify = useNotify()
const route = useRoute()

// 顶层资源视角：本地物理资源 / 云端 API 资源
const resourceMode = ref<'local' | 'cloud'>(route.query.tab === 'cloud' ? 'cloud' : 'local')
const cloudStats = ref({ total: 0, active: 0, keyConfigured: 0 })
const updateCloudStats = (stats: { total: number; active: number; keyConfigured: number }) => {
  cloudStats.value = stats
}

// 实例选择下拉框展开状态
const probeDropdownOpen = ref(false)
function toggleProbeDropdown() { probeDropdownOpen.value = !probeDropdownOpen.value }
function selectProbe(id: string) { selectedProbeId.value = id; probeDropdownOpen.value = false; handleProbeChange() }
const selectedProbeLabel = computed(() => {
  if (!selectedProbeId.value) return '全部节点'
  const p = availableProbes.value.find(x => x.id === selectedProbeId.value)
  return p ? p.name : '全部节点'
})

// 当前激活的 Tab
const activeTab = ref<'models' | 'nodes'>('models')

// 选中的探针 ID
const selectedProbeId = ref<string>('')

// 加载状态
const loading = ref(false)
const refreshing = ref(false)
const error = ref<string | null>(null)

// 统计信息
const modelStats = ref({
  total: 0,
  byType: {} as Record<string, number>
})

const nodeStats = ref({
  total: 0,
  installed: 0
})

// 子组件引用
const modelsPanelRef = ref<any>(null)
const customNodesPanelRef = ref<any>(null)

// 可用探针列表
const availableProbes = ref<any[]>([])

// 刷新资产（纯物理扫盘，不依赖探针/ComfyUI 在线状态）
const refreshAssets = async () => {
  try {
    refreshing.value = true
    const payload = selectedProbeId.value ? { gpu_id: selectedProbeId.value } : {}

    const res = await axios.post('/api/assets/refresh', payload)

    if (res.data.message === 'success') {
      notify.success(res.data.data)
      modelsPanelRef.value?.fetchModels()
      customNodesPanelRef.value?.fetchNodes()
    } else {
      notify.error('刷新失败')
    }
  } catch (error: any) {
    console.error('刷新资产失败:', error)
    notify.error('刷新失败: ' + (error.response?.data?.error || error.message))
  } finally {
    refreshing.value = false
  }
}

// 切换探针
const handleProbeChange = () => {
  console.log('切换到探针:', selectedProbeId.value || '全部')
}

// 更新模型统计
const updateModelStats = (stats: any) => {
  modelStats.value = stats
}

// 更新插件统计
const updateNodeStats = (stats: any) => {
  nodeStats.value = stats
}

// 加载探针列表
const loadProbes = async () => {
  try {
    const res = await axios.get('/api/probes/')
    if (res.data.message === 'success') {
      availableProbes.value = res.data.probes.map((p: any) => {
        const gpuName = p.gpu_info?.name
        const safeGpuName = (gpuName && gpuName !== 'unknown' && gpuName !== 'Unknown') ? gpuName : null
        const displayName = safeGpuName ? `${p.name} (${safeGpuName})` : (p.name || '未命名')
        // Host 可达性：后端 TCP 连通测试，通了就能扫盘
        const isOnline = p.host_reachable === true
        return {
          id: p.id,
          name: displayName,
          isOnline,
          status: p.status,
          url: p.url || '',
        }
      })
      // 默认选中本机探针（127.0.0.1 / localhost）
      if (!selectedProbeId.value) {
        const local = availableProbes.value.find(
          (p: any) => p.url.includes('127.0.0.1') || p.url.includes('localhost')
        )
        if (local) selectedProbeId.value = local.id
      }
    }
  } catch (error: any) {
    console.error('加载探针列表失败:', error)
  }
}

// 初始化
onMounted(() => {
  loadProbes()
})

// keep-alive 缓存返回时刷新探针列表
onActivated(() => {
  loadProbes()
})
</script>

<style scoped>
/* === Page background === */
.assets-view {
  min-height: 100%;
  background: var(--color-bg-primary);
  background-image:
    radial-gradient(circle at 10% 20%, var(--color-brand-primary-soft) 0%, transparent 50%),
    radial-gradient(circle at 90% 80%, rgba(255, 0, 170, 0.025) 0%, transparent 50%);
}

/* === 本地 / 云端顶层切换 === */
.mode-switch {
  display: inline-flex;
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--color-border-primary);
  border-radius: 12px;
  background: var(--color-bg-tertiary);
}
.mode-btn {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 8px 14px;
  border: none;
  border-radius: 9px;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.mode-btn.active {
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
}
.mode-count {
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.18);
  font-size: 10px;
  font-weight: 600;
}
.mode-btn.active .mode-count {
  background: rgba(255, 255, 255, 0.18);
}

/* === Tab underline === */
.tab-underline {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: var(--color-primary-400);
}

/* 注：文字色与背景边框工具类已收敛到 style.css 全局，页内不再重复定义 */

/* === Instance dropdown === */
.probe-dropdown { position: relative; min-width: 240px; }
.probe-dropdown-trigger {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; padding: 8px 12px;
  background: var(--color-bg-tertiary); border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px; color: var(--color-text-primary); font-size: 13px;
  cursor: pointer; transition: border-color 0.2s;
}
.probe-dropdown-trigger:hover { border-color: var(--color-brand-primary); }
.dropdown-arrow { transition: transform 0.2s; color: var(--color-text-quaternary); }
.dropdown-arrow.open { transform: rotate(180deg); }

.probe-dropdown-backdrop { position: fixed; top: 0; left: 0; right: 0; bottom: 0; z-index: 99; }

.probe-dropdown-menu {
  position: absolute; top: calc(100% + 4px); left: 0; right: 0;
  background: var(--color-bg-secondary); border: 1px solid var(--color-brand-primary-soft);
  border-radius: 8px; overflow: hidden; z-index: 100;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.6);
  max-height: 320px; overflow-y: auto;
}
.probe-option {
  display: flex; align-items: center; gap: 8px;
  width: 100%; padding: 8px 12px; background: transparent; border: none;
  color: var(--color-text-secondary); font-size: 13px; cursor: pointer;
  transition: background 0.15s; text-align: left;
}
.probe-option:hover { background: var(--color-brand-primary-soft); }
.probe-option.active { background: var(--color-brand-primary-soft); color: var(--color-primary-400); }
.status-icon-online { color: #4ade80; flex-shrink: 0; }
.status-icon-offline { color: #f87171; flex-shrink: 0; }
.status-dot { opacity: 0.4; flex-shrink: 0; }
</style>