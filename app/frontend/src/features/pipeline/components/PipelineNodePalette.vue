/**
 * 节点库组件 - 左侧节点面板
 * 负责节点搜索、分组、拖拽
 */

<template>
  <div class="node-palette" :class="{ collapsed }">
    <!-- 抽屉把手：折叠/展开按钮 -->
    <button class="palette-drawer-handle" @click="collapsed = !collapsed" :title="collapsed ? '展开节点库' : '折叠节点库'">
      <component :is="collapsed ? ChevronRight : ChevronLeft" :size="14" />
    </button>

    <div v-show="!collapsed" class="palette-body">
    <!-- 头部：可折叠 -->
    <div class="palette-header-section">
    <div class="palette-topbar" @click="headerCollapsed = !headerCollapsed">
      <h3 class="palette-title">节点库</h3>
      <div class="topbar-right">
        <span class="palette-count">{{ totalCount }}</span>
        <component :is="headerCollapsed ? ChevronDown : ChevronUp" :size="14" class="header-collapse-icon" />
      </div>
    </div>

    <div v-show="!headerCollapsed" class="palette-header-body">
    <!-- 搜索框 -->
    <div class="search-box">
      <n-input
        v-model:value="palette.searchQuery.value"
        placeholder="搜索节点 / 标签..."
        clearable
        size="medium"
        @keydown.esc="palette.searchQuery.value = ''"
      >
        <template #prefix>
          <Search :size="16" />
        </template>
      </n-input>
    </div>

    <!-- 筛选芯片 -->
    <PaletteFilterBar
      v-model:selected-data-types="palette.selectedDataTypes.value"
      v-model:selected-source="palette.selectedSource.value"
      v-model:selected-provider="palette.selectedProvider.value"
      :available-providers="availableProviders"
      :has-param-schema-nodes="hasParamSchemaNodes"
      :has-cloud-nodes="hasCloudNodes"
    />
    </div>
    </div>

    <!-- 收藏栏 -->
    <div v-if="favoriteNodes.length > 0" class="favorite-section">
      <div class="favorite-header" @click="favoriteCollapsed = !favoriteCollapsed">
        <span class="favorite-caret" :class="{ collapsed: favoriteCollapsed }">▸</span>
        <Star :size="14" class="favorite-icon" />
        <span class="favorite-title">收藏</span>
        <span class="favorite-count">{{ favoriteNodes.length }}</span>
      </div>
      <div v-show="!favoriteCollapsed" class="favorite-nodes">
        <!-- 参数 IO 节点 -->
        <div v-if="favoriteNodesByCategory.ioNodes.length > 0" class="favorite-category">
          <div class="favorite-category-title">参数 IO 节点</div>
          <PaletteNodeRow
            v-for="node in favoriteNodesByCategory.ioNodes"
            :key="node.definition.type"
            :node="node"
            :is-favorited="true"
            @add-node="onAddNode"
            @drag-start="onDragStart"
            @hover="onNodeHover"
            @hover-end="onNodeHoverEnd"
            @toggle-favorite="onToggleFavorite"
          />
        </div>

        <!-- 插件节点 -->
        <div v-if="favoriteNodesByCategory.pluginNodes.length > 0" class="favorite-category">
          <div class="favorite-category-title">插件节点</div>
          <PaletteNodeRow
            v-for="node in favoriteNodesByCategory.pluginNodes"
            :key="node.definition.type"
            :node="node"
            :is-favorited="true"
            @add-node="onAddNode"
            @drag-start="onDragStart"
            @hover="onNodeHover"
            @hover-end="onNodeHoverEnd"
            @toggle-favorite="onToggleFavorite"
          />
        </div>

        <!-- 参数单节点 -->
        <div v-if="favoriteNodesByCategory.paramSchemaNodes.length > 0" class="favorite-category">
          <div class="favorite-category-title">参数单节点</div>
          <PaletteNodeRow
            v-for="node in favoriteNodesByCategory.paramSchemaNodes"
            :key="node.definition.type"
            :node="node"
            :is-favorited="true"
            @add-node="onAddNode"
            @drag-start="onDragStart"
            @hover="onNodeHover"
            @hover-end="onNodeHoverEnd"
            @toggle-favorite="onToggleFavorite"
          />
        </div>
      </div>
    </div>

    <!-- 分类 Tab -->
    <div class="palette-tabs palette-tabs-body">
      <button
        v-for="tab in CATEGORY_TABS"
        :key="tab.key"
        @click="categoryTab = tab.key"
        :class="['palette-tab', categoryTab === tab.key ? 'tab-active' : '']"
      >
        <component :is="tab.icon" :size="13" />
        <span>{{ tab.label }}</span>
        <span class="tab-count">{{ getCategoryNodeCount(tab.key) }}</span>
      </button>
      <button class="palette-tab palette-tab-action" @click="onCreateGroup()" title="新建分组（选中分组后在其下创建子分组）">
        <FolderPlus :size="13" />
      </button>
    </div>

    <!-- 分组列表 -->
    <div class="palette-tree" @contextmenu="onPaletteTreeContextMenu">
      <PaletteSection
        v-for="section in filteredSections"
        :key="section.key"
        :section="section"
        :favorite-node-types="favoriteNodeTypes"
        :active-section-key="activeSectionKey"
        @toggle="palette.toggleCollapsed"
        @select="onSelectSection"
        @add-node="onAddNode"
        @drag-start="onDragStart"
        @hover="onNodeHover"
        @hover-end="onNodeHoverEnd"
        @navigate-templates="onNavigateTemplates"
        @section-context-menu="onSectionContextMenu"
        @sub-section-context-menu="onSubSectionContextMenu"
        @node-context-menu="onNodeContextMenu"
        @node-dropped="onNodeDropped"
        @toggle-favorite="onToggleFavorite"
      />
    </div>

    <!-- 预览浮层 -->
    <PaletteNodePreview ref="previewRef" />

    <!-- 右键菜单 -->
    <PaletteContextMenu
      :visible="ctxMenu.visible"
      :x="ctxMenu.x"
      :y="ctxMenu.y"
      :items="ctxMenu.items"
      @close="ctxMenu.visible = false"
    />
    </div>
  </div>
</template>

<script setup lang="ts">
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'
import { ref, computed, reactive, toRef, h } from 'vue'
import { useRouter } from 'vue-router'
import { NInput, NButton, NSpace, useMessage, useDialog } from 'naive-ui'
import {
  Search, ChevronDown, ChevronUp, Star,
  FolderPlus, Folder, Pencil, Trash2, RotateCcw, LogOut,
  ChevronLeft, ChevronRight, ArrowLeftRight, Puzzle, FileText
} from 'lucide-vue-next'
import { useNodePalette } from '../composables/useNodePalette'
import type { NodeDefinition } from '../types'
import type { PaletteNode, PaletteSection as PaletteSectionType, PaletteSubSection as PaletteSubSectionType } from '../composables/useNodePalette'
import PaletteSection from './palette/PaletteSection.vue'
import PaletteFilterBar from './palette/PaletteFilterBar.vue'
import PaletteNodeRow from './palette/PaletteNodeRow.vue'
import PaletteNodePreview from './palette/PaletteNodePreview.vue'
import PaletteContextMenu from './palette/PaletteContextMenu.vue'
import type { ContextMenuItem } from './palette/PaletteContextMenu.vue'

interface Props {
  nodes: NodeDefinition[]
}

interface Emits {
  (e: 'add-node', nodeType: string, position: { x: number; y: number }): void
  (e: 'drag-start', nodeType: string): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const router = useRouter()
const previewRef = ref<InstanceType<typeof PaletteNodePreview> | null>(null)
const collapsed = ref(window.innerWidth < 960)
const headerCollapsed = ref(true)
const favoriteCollapsed = ref(true)
const activeSectionKey = ref<string | null>(null)
const categoryTab = ref<'builtin' | 'plugin' | 'param_schema'>('builtin')

const CATEGORY_TABS = [
  { key: 'builtin' as const, label: '参数IO', icon: ArrowLeftRight },
  { key: 'plugin' as const, label: '插件', icon: Puzzle },
  { key: 'param_schema' as const, label: '参数单', icon: FileText },
]

const filteredSections = computed(() =>
  palette.sections.value.filter(s => s.key === categoryTab.value)
)

function getCategoryNodeCount(key: string): number {
  const section = palette.sections.value.find(s => s.key === key)
  return section?.count ?? 0
}

const palette = useNodePalette(toRef(props, 'nodes'))

// 🆕 收藏节点列表（从 localStorage 读取）
const favoriteNodeTypes = ref<string[]>([])

// 🆕 加载收藏列表
function loadFavorites() {
  try {
    const stored = safeLocalStorage.getItem('pipeline_favorite_nodes')
    if (stored) {
      favoriteNodeTypes.value = JSON.parse(stored)
    }
  } catch (e) {
    console.error('加载收藏列表失败:', e)
  }
}

// 🆕 保存收藏列表
function saveFavorites() {
  try {
    safeLocalStorage.setItem('pipeline_favorite_nodes', JSON.stringify(favoriteNodeTypes.value))
  } catch (e) {
    console.error('保存收藏列表失败:', e)
  }
}

// 🆕 切换收藏状态
function onToggleFavorite(nodeType: string) {
  const index = favoriteNodeTypes.value.indexOf(nodeType)
  if (index > -1) {
    favoriteNodeTypes.value.splice(index, 1)
  } else {
    favoriteNodeTypes.value.push(nodeType)
  }
  saveFavorites()
}

// 🆕 收藏节点列表
const favoriteNodes = computed<PaletteNode[]>(() => {
  const validNodes: PaletteNode[] = []
  const invalidTypes: string[] = []

  favoriteNodeTypes.value.forEach(type => {
    const node = props.nodes.find(n => n.type === type)
    if (node) {
      validNodes.push({
        definition: node,
        displayName: node.metadata.displayName,
        description: node.metadata.description,
        icon: node.metadata.icon || 'Package',
        provider: node.metadata.provider,
        engineType: node.metadata.engineType,
      })
    } else {
      invalidTypes.push(type)
    }
  })

  // 清理失效的节点类型
  if (invalidTypes.length > 0) {
    favoriteNodeTypes.value = favoriteNodeTypes.value.filter(
      type => !invalidTypes.includes(type)
    )
    saveFavorites()
  }

  return validNodes
})

// 🆕 收藏节点按类型分组
const favoriteNodesByCategory = computed(() => {
  const ioNodes: PaletteNode[] = []
  const pluginNodes: PaletteNode[] = []
  const paramSchemaNodes: PaletteNode[] = []

  favoriteNodes.value.forEach(node => {
    const category = node.definition.metadata.category
    if (category === 'builtin') {
      ioNodes.push(node)
    } else if (category === 'plugin') {
      pluginNodes.push(node)
    } else if (category === 'param_schema' || category === 'workflow_template') {
      paramSchemaNodes.push(node)
    }
  })

  return { ioNodes, pluginNodes, paramSchemaNodes }
})

// 初始化时加载收藏列表
loadFavorites()

const totalCount = computed(() => props.nodes.length)

const availableProviders = computed(() => {
  const providers = new Set<string>()
  props.nodes.forEach(node => {
    if (node.metadata.category === 'param_schema' || node.metadata.category === 'workflow_template') {
      const provider = node.metadata.provider || node.metadata.tags.find(t => t.startsWith('provider:'))?.replace('provider:', '')
      if (provider) providers.add(provider)
    }
  })
  return Array.from(providers)
})

const hasParamSchemaNodes = computed(() => {
  return props.nodes.some(n => n.metadata.category === 'param_schema' || n.metadata.category === 'workflow_template')
})

const hasCloudNodes = computed(() => {
  return props.nodes.some(n => {
    if (n.metadata.category !== 'param_schema' && n.metadata.category !== 'workflow_template') return false
    const engineType = n.metadata.engineType || n.metadata.tags.find(t => t.startsWith('engine:'))?.replace('engine:', '')
    return engineType === 'cloud' || engineType === 'cloud_image' || engineType === 'gpt_image'
  })
})

const recentNodes = computed<PaletteNode[]>(() => {
  const recentTypes = palette.recentNodeTypes.value.slice(0, 6)
  const validNodes: PaletteNode[] = []
  const invalidTypes: string[] = []

  recentTypes.forEach(type => {
    const node = props.nodes.find(n => n.type === type)
    if (node) {
      validNodes.push({
        definition: node,
        displayName: node.metadata.displayName,
        description: node.metadata.description,
        icon: node.metadata.icon || 'Package',
        provider: node.metadata.provider,
        engineType: node.metadata.engineType,
      })
    } else {
      invalidTypes.push(type)
    }
  })

  // 清理失效的节点类型
  if (invalidTypes.length > 0) {
    palette.recentNodeTypes.value = palette.recentNodeTypes.value.filter(
      type => !invalidTypes.includes(type)
    )
  }

  return validNodes
})

function onAddNode(nodeType: string) {
  const offset = {
    x: 120 + Math.random() * 60,
    y: 120 + Math.random() * 60
  }
  emit('add-node', nodeType, offset)
  palette.pinRecent(nodeType)
}

function onDragStart(nodeType: string) {
  emit('drag-start', nodeType)
  palette.pinRecent(nodeType)
}

function onNodeHover(node: PaletteNode, event: MouseEvent) {
  previewRef.value?.show(node, event)
}

function onNodeHoverEnd() {
  previewRef.value?.hide()
}

function onNavigateTemplates() {
  router.push('/templates')
}

// ===== 右键菜单 & 分组管理 =====
const message = useMessage()
const dialog = useDialog()

const ctxMenu = reactive({
  visible: false,
  x: 0,
  y: 0,
  items: [] as ContextMenuItem[],
})

function showMenu(event: MouseEvent, items: ContextMenuItem[]) {
  ctxMenu.x = event.clientX
  ctxMenu.y = event.clientY
  ctxMenu.items = items
  ctxMenu.visible = true
}

function promptText(opts: { title: string; placeholder?: string; initial?: string; confirmText?: string }): Promise<string | null> {
  return new Promise(resolve => {
    const value = ref(opts.initial ?? '')
    let settled = false
    const finish = (result: string | null) => {
      if (settled) return
      settled = true
      resolve(result)
    }
    const d = dialog.create({
      title: opts.title,
      showIcon: false,
      content: () => h(NInput, {
        value: value.value,
        'onUpdate:value': (v: string) => { value.value = v },
        placeholder: opts.placeholder,
        autofocus: true,
        onKeydown: (e: KeyboardEvent) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            d.destroy()
            finish(value.value.trim() || null)
          }
        },
      }),
      positiveText: opts.confirmText || '确定',
      negativeText: '取消',
      onPositiveClick: () => finish(value.value.trim() || null),
      onNegativeClick: () => finish(null),
      onClose: () => finish(null),
    })
  })
}

function onSelectSection(key: string) {
  activeSectionKey.value = activeSectionKey.value === key ? null : key
}

async function onCreateGroup(parentKey?: string) {
  // 优先使用当前选中的分组作为父级
  const parent = parentKey ?? activeSectionKey.value
  const name = await promptText({
    title: parent ? `新建子分组（在 "${getSectionName(parent)}" 下）` : '新建根分组',
    placeholder: '分组名称',
    confirmText: '创建',
  })
  if (!name) return
  try {
    palette.createGroup(name as string, parent ?? undefined)
    message.success(`已创建分组 "${name}"`)
  } catch (e: any) {
    message.error(e?.message || '创建失败')
  }
}

function getSectionName(key: string): string {
  const section = palette.sections.value.find(s => s.key === key)
  if (section) return section.name
  for (const s of palette.sections.value) {
    const sub = findSubSection(s, key)
    if (sub) return sub.name
  }
  return key
}

function findSubSection(section: any, key: string): any {
  for (const sub of section.subSections || []) {
    if (sub.key === key) return sub
    const nested = findSubSection(sub, key)
    if (nested) return nested
  }
  return null
}

async function renameCustomGroup(section: PaletteSectionType) {
  const name = await promptText({
    title: '重命名分组',
    placeholder: '新名称',
    initial: section.name,
    confirmText: '保存',
  })
  if (!name || name === section.name) return
  try {
    palette.renameGroup(section.key, name)
    message.success('已重命名')
  } catch (e: any) {
    message.error(e?.message || '重命名失败')
  }
}

async function renameSystemSection(section: PaletteSectionType) {
  const name = await promptText({
    title: '重命名系统分组',
    placeholder: '新名称',
    initial: section.name,
    confirmText: '保存',
  })
  if (!name || name === section.name) return
  palette.renameSection(section.key, name)
  message.success('已重命名')
}

function deleteCustomGroup(section: PaletteSectionType) {
  const subCount = countSubGroups(section.subSections)
  const subInfo = subCount > 0 ? `（含 ${subCount} 个子分组）` : ''
  dialog.warning({
    title: `删除分组 "${section.name}"？`,
    content: `分组中的 ${section.count} 个节点会回到原系统分组，节点本身不会被删除。${subInfo}`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: () => {
      palette.deleteGroup(section.key)
      message.success('已删除')
    },
  })
}

function countSubGroups(subSections: PaletteSubSectionType[]): number {
  let n = 0
  for (const s of subSections) {
    if (s.isCustom) n++
    n += countSubGroups(s.subSections)
  }
  return n
}


async function onRenameSubGroup(subSection: PaletteSubSectionType) {
  const name = await promptText({
    title: '重命名子分组',
    placeholder: '新名称',
    initial: subSection.name,
    confirmText: '保存',
  })
  if (!name || name === subSection.name) return
  try {
    palette.renameGroup(subSection.key, name)
    message.success('已重命名')
  } catch (e: any) {
    message.error(e?.message || '重命名失败')
  }
}

function onDeleteSubGroup(subSection: PaletteSubSectionType) {
  dialog.warning({
    title: `删除子分组 "${subSection.name}"？`,
    content: `子分组中的 ${subSection.count} 个节点会回到原系统分组，节点本身不会被删除。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: () => {
      palette.deleteGroup(subSection.key)
      message.success('已删除')
    },
  })
}

function onSubSectionContextMenu(subSection: PaletteSubSectionType, event: MouseEvent) {
  if (!subSection.isCustom) return
  showMenu(event, [
    { label: '新建分组', icon: FolderPlus, onClick: () => onCreateGroup(subSection.key) },
    { label: '重命名', icon: Pencil, onClick: () => onRenameSubGroup(subSection) },
    { label: '删除', icon: Trash2, danger: true, onClick: () => onDeleteSubGroup(subSection) },
  ])
}

function onPaletteTreeContextMenu(event: MouseEvent) {
  // 只在点击空白区域时弹出（避免与 section/node 的右键菜单重叠）
  const target = event.target as HTMLElement
  if (target.closest('.palette-section')) return
  event.preventDefault()
  showMenu(event, [
    { label: '新建分组', icon: FolderPlus, onClick: () => onCreateGroup() },
  ])
}

function onSectionContextMenu(section: PaletteSectionType, event: MouseEvent) {
  if (section.isCustom) {
    showMenu(event, [
      { label: '新建分组', icon: FolderPlus, onClick: () => onCreateGroup(section.key) },
      { divider: true },
      { label: '重命名', icon: Pencil, onClick: () => renameCustomGroup(section) },
      { label: '删除分组', icon: Trash2, danger: true, onClick: () => deleteCustomGroup(section) },
    ])
  } else {
    showMenu(event, [
      { label: '新建分组', icon: FolderPlus, onClick: () => onCreateGroup(section.key) },
      { divider: true },
      { label: '重命名', icon: Pencil, onClick: () => renameSystemSection(section) },
      { label: '恢复默认名称', icon: RotateCcw, onClick: () => { palette.resetSectionName(section.key); message.success('已恢复') } },
    ])
  }
}

function onNodeContextMenu(node: PaletteNode, event: MouseEvent) {
  const customGroups = palette.customGroups.value
  const currentGroup = customGroups.find(g =>
    palette.sections.value.find(s => s.key === g.key)?.nodes.some(n => n.definition.type === node.definition.type)
  )

  const moveItems: ContextMenuItem[] = customGroups
    .filter(g => g.key !== currentGroup?.key)
    .map(g => ({
      label: g.name,
      icon: Folder,
      onClick: () => {
        palette.assignNode(node.definition.type, g.key)
        message.success(`已移动到 "${g.name}"`)
      },
    }))

  const items: ContextMenuItem[] = []

  if (moveItems.length > 0) {
    items.push({ label: '移动到分组', disabled: true, hint: '↓' })
    items.push(...moveItems)
    items.push({ divider: true })
  }

  items.push({
    label: '新建分组并移入…',
    icon: FolderPlus,
    onClick: async () => {
      const name = await promptText({ title: '新建分组', placeholder: '分组名称', confirmText: '创建并移入' })
      if (!name) return
      try {
        const g = palette.createGroup(name)
        palette.assignNode(node.definition.type, g.key)
        message.success(`已创建 "${name}" 并移入`)
      } catch (e: any) {
        message.error(e?.message || '创建失败')
      }
    },
  })

  if (currentGroup) {
    items.push({
      label: `移出 "${currentGroup.name}"`,
      icon: LogOut,
      onClick: () => {
        palette.assignNode(node.definition.type, null)
        message.success('已移回系统分组')
      },
    })
  }

  showMenu(event, items)
}

function onNodeDropped(nodeType: string, targetGroupKey: string | null) {
  palette.assignNode(nodeType, targetGroupKey)
  // 轻量反馈即可，避免刷屏
  if (targetGroupKey) {
    const group = palette.customGroups.value.find(g => g.key === targetGroupKey)
    if (group) message.success(`移动到 "${group.name}"`, { duration: 1500 })
  } else {
    message.success('移回系统分组', { duration: 1500 })
  }
}
</script>

<style scoped>
.node-palette {
  position: relative;
  width: min(var(--size-node-palette-width), 340px);
  background: var(--color-bg-glass);
  border-right: 1px solid var(--color-border-primary);
  overflow: hidden;
  padding: var(--spacing-4);
  backdrop-filter: blur(var(--blur-md));
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow-lg);
  transition: width 0.25s ease;
  flex-shrink: 0;
  box-sizing: border-box;
  z-index: 2;
}

.node-palette.collapsed {
  width: 40px;
  padding: var(--spacing-2);
}

@media (max-width: 960px) {
  .node-palette:not(.collapsed) {
    position: absolute;
    inset: 0 auto 0 0;
    width: min(320px, calc(100vw - 56px));
    box-shadow: var(--shadow-xl, 0 16px 40px rgba(0, 0, 0, 0.35));
    z-index: 900;
  }
}

.palette-drawer-handle {
  position: absolute;
  right: -1px;
  top: 50%;
  transform: translateY(-50%);
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 56px;
  background: var(--color-surface-muted);
  border: 1px solid var(--color-border-card);
  border-right: none;
  border-radius: 6px 0 0 6px;
  color: var(--color-text-quaternary);
  cursor: pointer;
  transition: all 0.2s;
  z-index: 10;
}

.palette-drawer-handle:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-default);
  color: var(--color-text-secondary);
  width: 22px;
}

.node-palette.collapsed .palette-drawer-handle {
  background: var(--color-interact-hover);
  border-color: var(--color-border-default);
}

.palette-body {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.palette-header-section {
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  padding: var(--spacing-3);
  margin-bottom: var(--spacing-3);
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}

.palette-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--spacing-2) 0 var(--spacing-3);
  margin-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
  cursor: pointer;
  user-select: none;
}

.palette-topbar:hover {
  color: var(--color-text-secondary);
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
}

.header-collapse-icon {
  color: var(--color-text-quaternary);
  transition: transform 0.2s;
  flex-shrink: 0;
}

.palette-topbar:hover .header-collapse-icon {
  color: var(--color-primary-400);
}

.palette-title {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-black);
  letter-spacing: var(--letter-spacing-widest);
  color: var(--color-text-quaternary);
  text-transform: uppercase;
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  margin: 0;
}

.palette-title::before {
  content: '';
  width: 3px;
  height: 14px;
  background: linear-gradient(180deg, var(--color-primary-500), var(--color-secondary-500));
  box-shadow: var(--shadow-glow-primary);
  border-radius: var(--radius-sm);
}

.palette-count {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  background: var(--color-surface-muted);
  border: 1px solid var(--color-border-secondary);
  font-weight: var(--font-weight-medium);
}

.search-box {
  position: relative;
  margin-bottom: var(--spacing-3);
}

.palette-tabs {
  display: flex;
  gap: 2px;
  margin-bottom: var(--spacing-3);
  background: var(--color-surface-muted);
  border-radius: 8px;
  padding: 3px;
}
.palette-tabs-body {
  margin-top: var(--spacing-3);
}

.palette-tab {
  display: flex;
  align-items: center;
  gap: 4px;
  flex: 1;
  padding: 5px 8px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-quaternary);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
  white-space: nowrap;
  justify-content: center;
}

.palette-tab:hover {
  color: var(--color-text-secondary);
  background: var(--color-interact-hover);
}

.palette-tab.tab-active {
  background: var(--color-brand-primary-soft);
  color: var(--color-primary-400);
  font-weight: 600;
}

.tab-count {
  font-size: 10px;
  opacity: 0.5;
  min-width: 16px;
  text-align: center;
}

.palette-tab.tab-active .tab-count {
  opacity: 0.8;
}

.palette-tab-action {
  flex: 0;
  padding: 5px 7px;
  border-radius: 6px;
}

.palette-tab-action:hover {
  color: var(--color-primary-400);
}

.recent-section {
  margin-bottom: var(--spacing-3);
  padding-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
}

.recent-header {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-2) var(--spacing-3);
  background: var(--color-status-warning-soft);
  border-radius: var(--radius-md);
  cursor: pointer;
  user-select: none;
  transition: all var(--transition-fast);
  border: 1px solid rgba(245, 158, 11, 0.2);
  margin-bottom: var(--spacing-2);
}

.recent-header:hover {
  background: rgba(245, 158, 11, 0.12);
  border-color: rgba(245, 158, 11, 0.35);
}

.recent-caret {
  display: inline-block;
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  transition: transform var(--transition-fast);
  width: 8px;
}

.recent-header:not(.collapsed) .recent-caret {
  transform: rotate(90deg);
}

.recent-icon {
  color: var(--color-brand-secondary, #fbbf24);
  flex-shrink: 0;
}

.recent-title {
  flex: 1;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
}

.recent-count {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  background: var(--color-surface-muted);
}

.recent-nodes {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
}

/* 🆕 收藏栏样式 */
.favorite-section {
  margin-bottom: var(--spacing-3);
  padding-bottom: var(--spacing-3);
  border-bottom: 1px solid var(--color-border-secondary);
}

.favorite-header {
  display: flex;
  align-items: center;
  gap: var(--spacing-2);
  padding: var(--spacing-2) var(--spacing-3);
  background: var(--color-status-warning-soft);
  border-radius: var(--radius-md);
  cursor: pointer;
  user-select: none;
  transition: all var(--transition-fast);
  border: 1px solid rgba(245, 158, 11, 0.2);
  margin-bottom: var(--spacing-2);
}

.favorite-header:hover {
  background: rgba(245, 158, 11, 0.12);
  border-color: rgba(245, 158, 11, 0.35);
}

.favorite-caret {
  display: inline-block;
  font-size: var(--font-size-xs);
  color: var(--color-text-quaternary);
  transition: transform var(--transition-fast);
  width: 8px;
}

.favorite-caret:not(.collapsed) {
  transform: rotate(90deg);
}

.favorite-icon {
  color: var(--color-brand-secondary, #fbbf24);
  flex-shrink: 0;
}

.favorite-title {
  flex: 1;
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
}

.favorite-count {
  font-size: var(--font-size-xs);
  font-family: var(--font-family-mono);
  color: var(--color-text-quaternary);
  padding: var(--spacing-1) var(--spacing-2);
  border-radius: var(--radius-full);
  background: var(--color-surface-muted);
}

.favorite-nodes {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-3);
}

.favorite-category {
  display: flex;
  flex-direction: column;
  gap: var(--spacing-1);
}

.favorite-category-title {
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-quaternary);
  text-transform: uppercase;
  letter-spacing: var(--letter-spacing-wider);
  padding: var(--spacing-1) var(--spacing-2);
  margin-bottom: var(--spacing-1);
}

.palette-tree {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding-right: var(--spacing-2);
}

.palette-tree::-webkit-scrollbar {
  width: 5px;
}

.palette-tree::-webkit-scrollbar-thumb {
  background: var(--color-widget-scrollbar-thumb);
  border-radius: var(--radius-sm);
}

.palette-tree::-webkit-scrollbar-thumb:hover {
  background: var(--color-widget-scrollbar-thumb-hover);
}
</style>
