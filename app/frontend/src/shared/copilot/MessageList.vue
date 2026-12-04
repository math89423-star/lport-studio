<!-- shared/copilot/MessageList.vue — 共享消息列表 (Pipeline + Creative 共用) -->
<script setup lang="ts">
import { computed, reactive, ref, watch, nextTick } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { renderMarkdown } from '@/composables/useMarkdown'
import type { ChatMessage, ProposalBlock, ProposalChange, BlueprintBlock, BlueprintMutations } from './types'
import { parseProposalBlock } from './proposalParser'
import { parseBlueprintBlock } from './blueprintParser'
import { autoApplyStore } from './autoApplyStore'
import { proposalStatusStore, blueprintStatusStore } from './proposalStatusStore'
import type { ParsedProposal } from './proposalParser'
import { Hand, Sparkles, Palette, ArrowRight, ChevronRight, ChevronDown, Globe, ExternalLink, Check, X, MessageSquare, Send, Pencil, Wrench, Search, Database, Loader, Brain } from 'lucide-vue-next'
import LoadingIndicator from './LoadingIndicator.vue'
import BlueprintPreview from './BlueprintPreview.vue'
import IrEditorCard from './IrEditorCard.vue'
import type { ToolProgress } from '@/stores/useSessionStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

interface Props {
  messages: ChatMessage[]
  loading: boolean
  loadingStage?: string
  loadingElapsed?: number
  loadingPhase?: 'upload' | 'vlm' | 'chat' | 'search' | 'tool' | null
  sessionId?: string | null
  /** T2: 当前流式对话中正在执行的工具列表 */
  activeTools?: ToolProgress[]
  /** 欢迎区定制（默认保持老文案，页面可传入专用引导） */
  welcomeTitle?: string
  welcomeDesc?: string
  welcomeHints?: string[]
}

interface Emits {
  (e: 'open-intent', intentId: string): void
  (e: 'stop'): void
  (e: 'focus-node', nodeId: string): void
  (e: 'send', text: string): void
  (e: 'apply-proposal', changes: ProposalChange[], templateId?: string): void
  (e: 'reject-proposal', messageId: string): void
  (e: 'refine-proposal', messageId: string, feedback: string): void
  (e: 'reedit', payload: { messageId: string; content: string }): void
  (e: 'apply-blueprint', mutations: BlueprintMutations): void
  (e: 'reject-blueprint', messageId: string): void
  (e: 'save-ir-dimension', messageId: string, dimKey: string, text: string): void
  (e: 'revert-ir-dimension', messageId: string, dimKey: string): void
  (e: 'flush-ir', messageId: string): void
  (e: 'revert-all-ir', messageId: string): void
  (e: 'send-ir-to-tool', messageId: string, toolKey: string): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

// ── 搜索结果展开/折叠 ──
const expandedSearches = reactive<Record<string, boolean>>({})

function toggleSearchResults(messageId: string) {
  expandedSearches[messageId] = !expandedSearches[messageId]
}

// ── 已处理 proposal 展开/折叠 (查看历史变更详情) ──
const expandedProposals = reactive<Record<string, boolean>>({})

function toggleProposalDetails(messageId: string) {
  expandedProposals[messageId] = !expandedProposals[messageId]
}

// ── T2: 工具进度卡 ──

/** 根据工具名返回对应 Lucide 图标 */
function getToolIcon(toolName: string) {
  const name = toolName.toLowerCase()
  if (name.includes('search') || name.includes('web')) return Search
  if (name.includes('db') || name.includes('database') || name.includes('sql')) return Database
  return Wrench
}

/** 工具进度卡展开/折叠 — 运行时自动展开，完成后自动折叠 */
const expandedTools = reactive<Record<number, boolean>>({})

function handleOpenIntent(message: ChatMessage) {
  if (message.intentId) {
    emit('open-intent', message.intentId)
  }
}

// ── ::clarify 块解析 (C6.2 + C6.3) ──
interface ParsedClarify {
  cleanContent: string
  options: string[]
}

function parseClarifyBlock(content: string): ParsedClarify {
  // 匹配 ::clarify ... ::end 块（末尾可选空白）
  const regex = /::clarify\s*\n([\s\S]*?)\n::end/
  const match = content.match(regex)
  if (!match) return { cleanContent: content, options: [] }

  const blockContent = match[1]
  // 提取 "- 选项文本" 行 (优先); 回退: 小模型可能不按 "- " 格式输出 → 取所有非空行
  const allLines = blockContent
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0)

  let optionLines = allLines
    .filter(line => /^-\s/.test(line))
    .map(line => line.replace(/^-\s+/, '').trim())

  // 回退: 若无 "- " 前缀行, 将所有非空行视为选项 (兼容 plain-text 格式)
  if (optionLines.length === 0) {
    optionLines = allLines
  }

  // 无有效选项 → 降级为纯文本 (C6.3)
  if (optionLines.length === 0) return { cleanContent: content, options: [] }

  const cleanContent = content.replace(regex, '').trim()
  return { cleanContent, options: optionLines.slice(0, 4) }
}

function handleQuickReply(text: string) {
  emit('send', text)
}

// ── 消息编辑 (reedit) ──
const editingId = ref<string | null>(null)
const editText = ref('')

// ── IR 编辑器浮窗状态 ──
const openIrEditorId = ref<string | null>(null)

function openIrEditor(messageId: string) {
  openIrEditorId.value = openIrEditorId.value === messageId ? null : messageId
}

function closeIrEditor() {
  openIrEditorId.value = null
}

function getIrPendingCount(msg: ChatMessage): number {
  return Object.keys(msg.ir_editor_pending || {}).length
}

function handleEditStart(message: ChatMessage) {
  editingId.value = message.id
  editText.value = message.content
}

function handleEditSave(message: ChatMessage) {
  const text = editText.value.trim()
  if (!text) {
    handleEditCancel()
    return
  }
  emit('reedit', { messageId: message.id, content: text })
  editingId.value = null
}

function handleEditCancel() {
  editingId.value = null
  editText.value = ''
}

// ── 组合渲染缓存: ::proposal + ::clarify 一次解析 ──
interface RenderCacheEntry {
  cleanContent: string
  proposal: ProposalBlock | null
  clarifyOptions: string[]
}

const renderCache = computed(() => {
  const map = new Map<string, RenderCacheEntry>()
  for (const m of props.messages) {
    if (m.role === 'assistant' && m.type !== 'card') {
      // ::proposal 先解析 (剥离)
      const proposalParsed = parseProposalBlock(m.content)
      // ::clarify 再解析 (在 proposal 剥离后的内容上)
      const clarifyParsed = parseClarifyBlock(proposalParsed.cleanContent)
      map.set(m.id, {
        cleanContent: clarifyParsed.cleanContent,
        proposal: proposalParsed.proposal,
        clarifyOptions: clarifyParsed.options,
      })
    }
  }
  return map
})

function getRenderEntry(msg: ChatMessage): RenderCacheEntry {
  return renderCache.value.get(msg.id) ?? { cleanContent: msg.content, proposal: null, clarifyOptions: [] }
}

// ── ::proposal 修改意见 (Other) 交互状态 ──
const refiningMessageId = ref<string | null>(null)
const refineText = ref('')

// ── ::proposal 状态追踪 (applied/rejected/auto-applied) ──
const proposalStatus = reactive<Record<string, 'applied' | 'rejected' | 'auto-applied'>>({})

// ── ::blueprint 拓扑变更状态 ──
const blueprintStatus = reactive<Record<string, 'applied' | 'rejected'>>({})

function getProposalStatus(msgId: string): 'pending' | 'applied' | 'rejected' | 'auto-applied' {
  return proposalStatus[msgId] || 'pending'
}

// ── 自动应用规则复选框状态 (per proposal card) ──
const autoApplyChecked = reactive<Record<string, boolean>>({})

// ── 监听新消息 → 匹配自动应用规则 → 自动 apply ──
const autoAppliedIds = new Set<string>()

watch(
  () => props.messages,
  (newMessages) => {
    for (const msg of newMessages) {
      if (autoAppliedIds.has(msg.id)) continue
      if (msg.role !== 'assistant' || msg.type === 'card') continue

      // 优先从 localStorage 恢复持久化的 proposal 状态
      if (!proposalStatus[msg.id] && props.sessionId) {
        const saved = proposalStatusStore.get(props.sessionId, msg.id)
        if (saved) {
          proposalStatus[msg.id] = saved
          continue // 已处理过，跳过 auto-apply 逻辑
        }
      }

      // ★ 同样从 localStorage 恢复 blueprint 状态
      if (!blueprintStatus[msg.id] && props.sessionId && (msg as any).blueprint) {
        const savedBp = blueprintStatusStore.get(props.sessionId, msg.id)
        if (savedBp) {
          blueprintStatus[msg.id] = savedBp
        }
      }

      if (proposalStatus[msg.id]) continue // 已处理过

      const parsed = parseProposalBlock(msg.content)
      if (!parsed.proposal) continue

      // 模版切换不自动应用 (操作太侵入性)
      if (parsed.proposal.templateId) continue

      if (autoApplyStore.matchesAny(parsed.proposal.changes)) {
        autoAppliedIds.add(msg.id)
        nextTick(() => {
          handleApplyProposal(msg.id, parsed.proposal!.changes, parsed.proposal!.templateId)
          proposalStatus[msg.id] = 'auto-applied'
          if (props.sessionId) {
            proposalStatusStore.set(props.sessionId, msg.id, 'auto-applied')
          }
        })
      }
    }
  },
  { deep: true, immediate: true },
)

function handleStartRefine(messageId: string) {
  refiningMessageId.value = messageId
  refineText.value = ''
}

function handleSubmitRefine(messageId: string) {
  const feedback = refineText.value.trim()
  if (!feedback) return
  emit('refine-proposal', messageId, feedback)
  refiningMessageId.value = null
  refineText.value = ''
}

function handleCancelRefine() {
  refiningMessageId.value = null
  refineText.value = ''
}

/** 用户点击"不再自动" — 删除覆盖该 proposal 字段的自动应用规则 */
function handleStopAutoApply(changes: ProposalChange[]) {
  const fields = changes.map(c => c.field)
  autoApplyStore.removeByFields(fields)
}

function handleApplyProposal(messageId: string, changes: ProposalChange[], templateId?: string) {
  proposalStatus[messageId] = 'applied'
  if (props.sessionId) {
    proposalStatusStore.set(props.sessionId, messageId, 'applied')
  }
  emit('apply-proposal', changes, templateId)

  // 用户勾选了"总是接受此类修改" → 持久化自动应用规则
  if (autoApplyChecked[messageId]) {
    const fields = changes.map(c => c.field)
    const label = changes.map(c => c.label).join(', ')
    autoApplyStore.add(fields, label)
    delete autoApplyChecked[messageId]
  }
}

function handleRejectProposal(messageId: string) {
  proposalStatus[messageId] = 'rejected'
  if (props.sessionId) {
    proposalStatusStore.set(props.sessionId, messageId, 'rejected')
  }
  emit('reject-proposal', messageId)
}

function getBlueprintStatus(msgId: string): 'pending' | 'applied' | 'rejected' {
  return blueprintStatus[msgId] || 'pending'
}

function handleApplyBlueprint(messageId: string, mutations: BlueprintMutations) {
  blueprintStatus[messageId] = 'applied'
  if (props.sessionId) {
    blueprintStatusStore.set(props.sessionId, messageId, 'applied')
  }
  emit('apply-blueprint', mutations)
}

function handleRejectBlueprint(messageId: string) {
  blueprintStatus[messageId] = 'rejected'
  if (props.sessionId) {
    blueprintStatusStore.set(props.sessionId, messageId, 'rejected')
  }
  emit('reject-blueprint', messageId)
}

// ── 辅助函数: 格式化显示值 (处理 null/undefined/对象) ──
function formatDisplayValue(val: any): string {
  if (val === null || val === undefined || val === '') return '(空)'
  if (typeof val === 'boolean') return val ? '是' : '否'
  if (typeof val === 'object') return JSON.stringify(val)
  return String(val)
}

/**
 * 防 LLM 幻觉: 交叉校验 proposal 中的 old 值是否与当前模板实际值一致。
 * 8B 小模型会将用户意图中的目标值当作当前值输出 (如 "换成月落无限" → old="月落无限"),
 * 本函数用 workspaceStore 的实时参数值纠正此幻觉。
 *
 * 策略: 直接 key 匹配 → label 模糊匹配 (mirror mapChangeKeys) → 兜底信任 agent
 */
function getDisplayOld(ch: { field: string; old: any; label?: string }): string {
  const store = useWorkspaceStore()
  const values = store.context.values || {}
  const schema = store.context.schema || []

  // 无模板上下文 → 信任 agent
  if (Object.keys(values).length === 0) {
    return formatDisplayValue(ch.old)
  }

  // 1) 直接 key 匹配
  if (ch.field in values && values[ch.field] !== undefined && values[ch.field] !== null && values[ch.field] !== '') {
    const actual = String(values[ch.field])
    const claimed = formatDisplayValue(ch.old)
    if (actual !== claimed && claimed !== '(空)') {
      console.warn(`⚠️ [Proposal] old 值已纠正 (${ch.label || ch.field}): agent "${claimed}" → 实际 "${actual}"`)
      return actual
    }
  }

  // 2) label 模糊匹配 (agent 可能输出 label 而非 key)
  if (schema.length > 0) {
    const byLabel = schema.find((p: any) =>
      p.label === ch.field ||
      p.label?.replace(/\s+/g, '') === ch.field?.replace(/\s+/g, '')
    )
    if (byLabel && byLabel.key in values && values[byLabel.key] !== undefined && values[byLabel.key] !== null && values[byLabel.key] !== '') {
      const actual = String(values[byLabel.key])
      const claimed = formatDisplayValue(ch.old)
      if (actual !== claimed && claimed !== '(空)') {
        console.warn(`⚠️ [Proposal] old 值已纠正 (label match ${ch.field}→${byLabel.key}): agent "${claimed}" → 实际 "${actual}"`)
        return actual
      }
    }
  }

  // 3) 兜底: 信任 agent
  return formatDisplayValue(ch.old)
}
</script>

<template>
  <div class="message-list">
    <!-- 欢迎消息 -->
    <div v-if="messages.length === 0 && !loading" class="welcome-message">
      <div class="welcome-icon"><component :is="Hand" :size="40" /></div>
      <div class="welcome-text">{{ props.welcomeTitle || '你好！我是你的 AI 助手。' }}</div>
      <div v-if="props.welcomeDesc" class="welcome-desc">{{ props.welcomeDesc }}</div>
      <div v-if="props.welcomeHints?.length" class="welcome-hints">
        <button
          v-for="(h, i) in props.welcomeHints"
          :key="i"
          class="welcome-hint"
          @click="emit('send', h)"
        >{{ h }}</button>
      </div>
    </div>

    <!-- 消息列表 -->
    <div v-for="message in messages" :key="message.id" :class="['message', `message-${message.role}`]">
      <div class="message-avatar">
        <component :is="resolveIcon(message.role === 'user' ? 'User' : 'Sparkles')" :size="14" />
      </div>
      <div class="message-content">
        <!-- thinkingPhase: 工具调用前的思考过程 — 折叠显示 -->
        <details v-if="message.thinkingPhase" class="thinking-details" open>
          <summary class="thinking-summary">
            <component :is="Brain" :size="14" class="thinking-icon" />
            <span>思考过程</span>
            <span class="thinking-chevron">▼</span>
          </summary>
          <div
            class="message-text markdown-body thinking-body"
            v-html="renderMarkdown(getRenderEntry(message).cleanContent)"
          ></div>
        </details>
        <!-- text 类型: 标准文本气泡 -->
        <!-- assistant 走 markdown 渲染 + ::clarify 选项按钮 + ::proposal 审批卡; user 保持纯文本 -->
        <template v-if="message.type !== 'card' && message.role === 'assistant' && !message.thinkingPhase">
          <div
            class="message-text markdown-body"
            v-html="renderMarkdown(getRenderEntry(message).cleanContent)"
          ></div>
          <div
            v-if="getRenderEntry(message).clarifyOptions.length > 0"
            class="clarify-options"
          >
            <button
              v-for="(opt, idx) in getRenderEntry(message).clarifyOptions"
              :key="idx"
              class="clarify-option-btn"
              @click="handleQuickReply(opt)"
            >
              <span class="clarify-option-text">{{ opt }}</span>
              <span class="clarify-option-arrow"><component :is="ChevronRight" :size="13" /></span>
            </button>
          </div>

          <!-- ::proposal 参数修改审批卡 -->
          <div
            v-if="getRenderEntry(message).proposal && getProposalStatus(message.id) === 'pending'"
            class="proposal-card"
          >
            <div class="proposal-header">
              <component :is="Sparkles" :size="14" class="proposal-icon" />
              <span class="proposal-title">建议修改参数</span>
            </div>
            <div class="proposal-summary">{{ getRenderEntry(message).proposal!.summary }}</div>
            <div class="proposal-changes">
              <div
                v-for="(ch, ci) in getRenderEntry(message).proposal!.changes"
                :key="ci"
                class="proposal-change-row"
              >
                <div class="proposal-change-field">
                  <span class="proposal-change-label">{{ ch.label }}</span>
                  <span class="proposal-change-values">
                    <code class="proposal-old-value">{{ getDisplayOld(ch) }}</code>
                    <component :is="ArrowRight" :size="12" class="proposal-arrow-icon" />
                    <code class="proposal-new-value">{{ formatDisplayValue(ch.new) }}</code>
                  </span>
                </div>
                <div class="proposal-change-reason">{{ ch.reason }}</div>
              </div>
            </div>
            <!-- 自动应用规则复选框 -->
            <label class="proposal-auto-apply-toggle">
              <input
                type="checkbox"
                :checked="autoApplyChecked[message.id] || false"
                @change="autoApplyChecked[message.id] = ($event.target as HTMLInputElement).checked"
              />
              <span>总是接受此类修改</span>
            </label>
            <div class="proposal-actions">
              <button class="proposal-btn proposal-btn-apply" @click="handleApplyProposal(message.id, getRenderEntry(message).proposal!.changes, getRenderEntry(message).proposal!.templateId)">
                <component :is="Check" :size="15" />
                <span>应用修改</span>
              </button>
              <button class="proposal-btn proposal-btn-reject" @click="handleRejectProposal(message.id)">
                <component :is="X" :size="15" />
                <span>拒绝</span>
              </button>
              <button v-if="refiningMessageId !== message.id" class="proposal-btn proposal-btn-refine" @click="handleStartRefine(message.id)">
                <component :is="MessageSquare" :size="15" />
                <span>修改意见</span>
              </button>
            </div>
            <!-- 修改意见内联输入 -->
            <div v-if="refiningMessageId === message.id" class="proposal-refine-row">
              <input
                v-model="refineText"
                class="proposal-refine-input"
                placeholder="输入修改意见，告诉 AI 怎么调整..."
                @keyup.enter="handleSubmitRefine(message.id)"
                @keyup.esc="handleCancelRefine"
                autofocus
              />
              <button class="proposal-refine-send" @click="handleSubmitRefine(message.id)" :disabled="!refineText.trim()">
                <component :is="Send" :size="14" />
              </button>
            </div>
          </div>

          <!-- ::proposal 已应用/已拒绝/自动应用 — 可展开查看历史详情 -->
          <div
            v-if="getRenderEntry(message).proposal && (getProposalStatus(message.id) === 'applied' || getProposalStatus(message.id) === 'rejected' || getProposalStatus(message.id) === 'auto-applied')"
            class="proposal-resolved"
          >
            <button class="proposal-resolved-toggle" @click="toggleProposalDetails(message.id)">
              <component
                :is="getProposalStatus(message.id) === 'rejected' ? X : Check"
                :size="14"
              />
              <span>{{
                getProposalStatus(message.id) === 'applied' ? '已应用参数修改' :
                getProposalStatus(message.id) === 'auto-applied' ? '已自动应用参数修改' :
                '已拒绝参数修改'
              }}</span>
              <span v-if="getProposalStatus(message.id) === 'auto-applied'" class="proposal-resolved-fields-summary">
                {{ getRenderEntry(message).proposal!.changes.map(c => `${c.label}=${formatDisplayValue(c.new)}`).join(', ') }}
              </span>
              <button
                v-if="getProposalStatus(message.id) === 'auto-applied'"
                class="proposal-auto-applied-undo"
                @click.stop="handleStopAutoApply(getRenderEntry(message).proposal!.changes)"
              >
                不再自动
              </button>
              <component
                :is="ChevronDown"
                :size="14"
                :class="['proposal-chevron', { expanded: expandedProposals[message.id] }]"
              />
            </button>

            <!-- 展开的只读 proposal 详情 -->
            <div v-if="expandedProposals[message.id]" class="proposal-resolved-details">
              <div class="proposal-summary">{{ getRenderEntry(message).proposal!.summary }}</div>
              <div class="proposal-changes">
                <div
                  v-for="(ch, ci) in getRenderEntry(message).proposal!.changes"
                  :key="ci"
                  class="proposal-change-row"
                >
                  <div class="proposal-change-field">
                    <span class="proposal-change-label">{{ ch.label }}</span>
                    <span class="proposal-change-values">
                      <code class="proposal-old-value">{{ getDisplayOld(ch) }}</code>
                      <component :is="ArrowRight" :size="12" class="proposal-arrow-icon" />
                      <code class="proposal-new-value">{{ formatDisplayValue(ch.new) }}</code>
                    </span>
                  </div>
                  <div class="proposal-change-reason">{{ ch.reason }}</div>
                </div>
              </div>
            </div>
          </div>

          <!-- ::blueprint 拓扑变更审批卡 -->
          <BlueprintPreview
            v-if="message.blueprint && getBlueprintStatus(message.id) === 'pending'"
            :blueprint="message.blueprint"
            @confirm="(mutations: BlueprintMutations) => handleApplyBlueprint(message.id, mutations)"
            @reject="() => handleRejectBlueprint(message.id)"
          />

          <!-- ::blueprint 已应用/已拒绝状态 -->
          <div
            v-if="message.blueprint && getBlueprintStatus(message.id) !== 'pending'"
            class="blueprint-resolved"
          >
            <span>
              {{ getBlueprintStatus(message.id) === 'applied' ? '✅ 已应用拓扑变更' : '❌ 已拒绝拓扑变更' }}
            </span>
          </div>
        </template>
        <!-- user 消息: 支持编辑重发 -->
        <div v-else-if="message.type !== 'card' && message.role === 'user'" class="message-user-row">
          <!-- 编辑模式 -->
          <textarea
            v-if="editingId === message.id"
            v-model="editText"
            class="edit-textarea"
            rows="2"
            @keydown.enter.exact.prevent="handleEditSave(message)"
            @keydown.escape="handleEditCancel"
            autofocus
          />
          <!-- 显示模式 + hover 编辑按钮 -->
          <div v-else class="message-text-wrapper">
            <span class="message-text">{{ message.content }}</span>
            <button
              v-if="!loading"
              class="edit-trigger-btn"
              title="编辑消息"
              @click="handleEditStart(message)"
            >
              <component :is="Pencil" :size="13" />
            </button>
          </div>
        </div>
        <div
          v-else-if="message.type !== 'card'"
          class="message-text"
        >{{ message.content }}</div>

        <!-- IR 意图编辑器触发按钮 + 浮窗 -->
        <div v-if="message.role === 'assistant' && message.ir_data" class="ir-trigger-wrapper">
          <button
            class="ir-trigger-btn"
            :class="{ 'ir-trigger-active': openIrEditorId === message.id }"
            @click="openIrEditor(message.id)"
            title="打开创作蓝图编辑器"
          >
            <Sparkles :size="14" />
            <span>创作蓝图</span>
            <span v-if="getIrPendingCount(message) > 0" class="ir-pending-badge">
              {{ getIrPendingCount(message) }}
            </span>
          </button>

          <IrEditorCard
            :ir-data="message.ir_data"
            :pending-edits="message.ir_editor_pending || {}"
            :visible="openIrEditorId === message.id"
            :disabled="false"
            :message-id="message.id"
            @save-dimension="(key: string, text: string) => emit('save-ir-dimension', message.id, key, text)"
            @revert-dimension="(key: string) => emit('revert-ir-dimension', message.id, key)"
            @flush="() => emit('flush-ir', message.id)"
            @revert-all="() => emit('revert-all-ir', message.id)"
            @send-to-tool="(toolKey: string) => emit('send-ir-to-tool', message.id, toolKey)"
            @close="closeIrEditor"
          />
        </div>

        <!-- card 类型: 占位 (无 IR 时回退) -->
        <div v-else-if="message.type === 'card'" class="card-placeholder">
          <span class="card-placeholder-label">[卡片消息]</span>
        </div>

        <!-- 联网搜索结果 (可展开卡片) -->
        <div
          v-if="message.role === 'assistant' && message.searchResults && message.searchResults.length > 0"
          class="search-results-card"
        >
          <button
            class="search-toggle-btn"
            @click="toggleSearchResults(message.id)"
          >
            <Globe :size="14" class="search-globe-icon" />
            <span>搜索了 {{ message.searchResults.length }} 个网页</span>
            <ChevronDown
              :size="14"
              :class="['search-chevron', { expanded: expandedSearches[message.id] }]"
            />
          </button>
          <div v-if="expandedSearches[message.id]" class="search-items">
            <a
              v-for="(item, idx) in message.searchResults"
              :key="idx"
              :href="item.url"
              target="_blank"
              rel="noopener noreferrer"
              class="search-item"
            >
              <div class="search-item-header">
                <span class="search-item-idx">{{ idx + 1 }}</span>
                <span class="search-item-title">{{ item.title }}</span>
                <ExternalLink :size="12" class="search-item-ext" />
              </div>
              <p class="search-item-snippet">{{ item.snippet }}</p>
            </a>
          </div>
        </div>

        <!-- 意图方案展开按钮 (Creative 场景) -->
        <div v-if="message.role === 'assistant' && message.intentId" class="intent-expand-card">
          <button class="expand-intent-btn" @click="handleOpenIntent(message)">
            <span class="btn-icon"><component :is="Palette" :size="14" /></span>
            <span class="btn-text">查看{{ message.variantCount ? ` ${message.variantCount} 个` : '' }}方案</span>
            <span class="btn-arrow"><component :is="ArrowRight" :size="14" /></span>
          </button>
        </div>

        <div class="message-time">
          {{ new Date(message.timestamp).toLocaleTimeString() }}
        </div>
      </div>
    </div>

    <!-- 加载状态 -->
    <LoadingIndicator
      v-if="loading"
      :loading-stage="loadingStage || '正在处理...'"
      :loading-elapsed="loadingElapsed || 0"
      :phase="loadingPhase"
      @cancel="emit('stop')"
    />

    <!-- T2: 工具进度卡 — 实时展示 Agent 工具调用进度 -->
    <div
      v-if="loading && activeTools && activeTools.length > 0"
      class="tool-progress-list"
    >
      <div
        v-for="(tool, idx) in activeTools"
        :key="idx"
        :class="['tool-progress-card', `tool-status-${tool.status}`]"
      >
        <button
          class="tool-card-header"
          @click="expandedTools[idx] = !expandedTools[idx]"
        >
          <!-- 状态图标 -->
          <Loader
            v-if="tool.status === 'running'"
            :size="14"
            class="tool-status-icon spin"
          />
          <Check
            v-else-if="tool.status === 'done'"
            :size="14"
            class="tool-status-icon tool-done"
          />
          <X
            v-else
            :size="14"
            class="tool-status-icon tool-error"
          />
          <!-- 工具图标和名称 -->
          <component :is="getToolIcon(tool.tool)" :size="14" class="tool-type-icon" />
          <span class="tool-name">{{ tool.tool }}</span>
          <span class="tool-status-text">
            <template v-if="tool.status === 'running'">执行中...</template>
            <template v-else-if="tool.status === 'done'">完成</template>
            <template v-else>失败</template>
          </span>
          <ChevronDown
            :size="13"
            :class="['tool-chevron', { expanded: expandedTools[idx] }]"
          />
        </button>

        <!-- 展开详情: 参数 + 结果/错误 -->
        <div v-if="expandedTools[idx]" class="tool-card-detail">
          <div class="tool-detail-section">
            <span class="tool-detail-label">参数</span>
            <code class="tool-detail-code">{{ JSON.stringify(tool.args) }}</code>
          </div>
          <div v-if="tool.status === 'done' && tool.resultPreview" class="tool-detail-section">
            <span class="tool-detail-label">结果</span>
            <span class="tool-detail-text">{{ tool.resultPreview }}</span>
          </div>
          <div v-if="tool.status === 'error' && tool.error" class="tool-detail-section">
            <span class="tool-detail-label">错误</span>
            <span class="tool-detail-text tool-error-text">{{ tool.error }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 20px 16px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
}

.welcome-message {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 32px 16px;
  text-align: center;
}

.welcome-icon {
  color: var(--color-text-tertiary);
}

.welcome-text {
  font-size: 15px;
  color: var(--color-text-secondary);
  font-weight: 500;
}

.welcome-desc {
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--color-text-tertiary);
  max-width: 300px;
}

.welcome-hints {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
  max-width: 300px;
  margin-top: 4px;
}

.welcome-hint {
  border: 1px solid var(--color-border-default);
  background: rgba(255, 255, 255, 0.025);
  color: var(--color-text-secondary);
  border-radius: 10px;
  padding: 8px 12px;
  font-size: 12.5px;
  line-height: 1.5;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s;
}

.welcome-hint:hover {
  border-color: var(--color-primary-border);
  background: var(--color-primary-soft);
  color: var(--color-text-primary);
}

.message {
  display: flex;
  gap: 10px;
  animation: msgSlideIn 0.25s ease-out;
}

@keyframes msgSlideIn {
  from { opacity: 0; transform: translateY(8px); }
  to   { opacity: 1; transform: translateY(0); }
}

.message-avatar {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: var(--color-bg-input);
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
}

.message-user .message-avatar {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.message-assistant .message-avatar {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
}

.message-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

/* ── 思考过程折叠 (thinkingPhase) ── */
.thinking-details {
  border: 1px solid var(--color-border-light, #e5e7eb);
  border-radius: 8px;
  background: var(--color-bg-subtle, #f9fafb);
  overflow: hidden;
}
.thinking-summary {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 12px;
  color: var(--color-text-secondary, #6b7280);
  user-select: none;
  list-style: none;  /* hide default disclosure triangle */
}
.thinking-summary::-webkit-details-marker {
  display: none;
}
.thinking-icon {
  flex-shrink: 0;
  color: var(--color-brand-primary, #7c3aed);
}
.thinking-chevron {
  margin-left: auto;
  font-size: 10px;
  transition: transform 0.2s;
}
.thinking-details[open] .thinking-chevron {
  transform: rotate(180deg);
}
.thinking-body {
  margin: 0 12px 10px;
  padding: 8px 12px;
  background: var(--color-bg-elevated, #fff);
  border-radius: 6px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--color-text-secondary, #6b7280);
}

.message-text {
  padding: 10px 14px;
  background: var(--color-bg-input);
  border-radius: 10px;
  color: var(--color-text-primary);
  font-size: 13px;
  line-height: 1.6;
  word-wrap: break-word;
}

.message-user .message-text {
  background: var(--color-brand-primary-soft);
  color: var(--color-text-primary);
}

/* user 消息行 + 编辑 */
.message-user-row {
  position: relative;
}

.message-text-wrapper {
  position: relative;
  display: inline-block;
  max-width: 100%;
}

.edit-trigger-btn {
  position: absolute;
  top: 4px;
  right: -28px;
  width: 24px;
  height: 24px;
  border-radius: 4px;
  border: none;
  background: var(--color-bg-elevated);
  color: var(--color-text-tertiary);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: opacity 0.15s, color 0.15s;
}

.message-user-row:hover .edit-trigger-btn,
.message-text-wrapper:hover .edit-trigger-btn {
  opacity: 1;
}

.edit-trigger-btn:hover {
  color: var(--color-brand-primary);
  background: var(--color-bg-input-hover);
}

.edit-textarea {
  width: 100%;
  padding: 8px 12px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-brand-primary);
  border-radius: 8px;
  color: var(--color-text-primary);
  font-size: 13px;
  line-height: 1.5;
  font-family: inherit;
  resize: vertical;
  outline: none;
  box-sizing: border-box;
}

.edit-textarea:focus {
  box-shadow: 0 0 0 2px var(--color-brand-primary-alpha);
}

/* card 占位 */
.card-placeholder {
  padding: 10px 14px;
  background: var(--color-bg-input);
  border: 1px dashed var(--color-border-default);
  border-radius: 10px;
  color: var(--color-text-tertiary);
  font-size: 13px;
}

.card-placeholder-label {
  font-style: italic;
}

.message-time {
  font-size: 11px;
  color: var(--color-text-tertiary);
  padding: 0 2px;
}

/* 意图展开按钮 (Creative 场景) */
.intent-expand-card {
  margin-top: 8px;
}

.expand-intent-btn {
  width: 100%;
  padding: 10px 14px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-border-default);
  border-radius: 8px;
  color: var(--color-brand-primary);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.expand-intent-btn:hover {
  background: var(--color-bg-input-hover);
  border-color: var(--color-brand-primary);
  transform: translateY(-1px);
}

.btn-icon { display: flex; align-items: center; }
.btn-text { flex: 1; text-align: left; }
.btn-arrow { transition: transform 0.2s; }

.expand-intent-btn:hover .btn-arrow {
  transform: translateX(3px);
}

/* 滚动条 */
.message-list::-webkit-scrollbar { width: 5px; }
.message-list::-webkit-scrollbar-track { background: transparent; }
.message-list::-webkit-scrollbar-thumb {
  background: var(--color-border-subtle);
  border-radius: 3px;
}
.message-list::-webkit-scrollbar-thumb:hover {
  background: var(--color-border-default);
}

/* ── Markdown 渲染内容 (窄侧栏 + 双主题) ── */
.markdown-body {
  /* 不撑爆面板宽度 */
  overflow-wrap: break-word;
  word-break: break-word;
  max-width: 100%;
}

/* 段落紧凑 */
.markdown-body :deep(p) {
  margin: 0.35em 0;
}
.markdown-body :deep(p:first-child) { margin-top: 0; }
.markdown-body :deep(p:last-child)  { margin-bottom: 0; }

/* 标题 */
.markdown-body :deep(h1),
.markdown-body :deep(h2),
.markdown-body :deep(h3),
.markdown-body :deep(h4),
.markdown-body :deep(h5),
.markdown-body :deep(h6) {
  margin: 0.6em 0 0.3em;
  line-height: 1.3;
  color: var(--color-text-primary);
}
.markdown-body :deep(h1:first-child),
.markdown-body :deep(h2:first-child),
.markdown-body :deep(h3:first-child) { margin-top: 0; }

/* 加粗 / 斜体 */
.markdown-body :deep(strong) { color: var(--color-text-primary); }

/* 列表 — 缩进不过深 */
.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  margin: 0.3em 0;
  padding-left: 1.4em;
}
.markdown-body :deep(li) {
  margin: 0.15em 0;
}

/* 行内代码 */
.markdown-body :deep(code) {
  padding: 0.15em 0.4em;
  border-radius: 4px;
  font-size: 0.9em;
  font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', ui-monospace, monospace;
  background: var(--color-bg-tertiary);
  color: var(--color-text-secondary);
}

/* 代码块 — 横向滚动 + 不刺眼 */
.markdown-body :deep(pre) {
  margin: 0.5em 0;
  padding: 0.7em 0.9em;
  border-radius: 8px;
  overflow-x: auto;
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-subtle);
}
.markdown-body :deep(pre code) {
  padding: 0;
  background: transparent;
  font-size: 0.85em;
  line-height: 1.55;
  color: var(--color-text-primary);
}

/* 表格 — 横向滚动 */
.markdown-body :deep(table) {
  width: 100%;
  max-width: 100%;
  margin: 0.5em 0;
  border-collapse: collapse;
  font-size: 0.85em;
  display: block;
  overflow-x: auto;
}
.markdown-body :deep(th),
.markdown-body :deep(td) {
  padding: 0.4em 0.65em;
  border: 1px solid var(--color-border-subtle);
  text-align: left;
}
.markdown-body :deep(th) {
  background: var(--color-bg-tertiary);
  color: var(--color-text-primary);
  font-weight: 600;
}

/* 链接 — 语义 token 色值 */
.markdown-body :deep(a) {
  color: var(--color-primary-400);
  text-decoration: none;
}
.markdown-body :deep(a:hover) {
  text-decoration: underline;
  color: var(--color-primary-300);
}

/* 引用 */
.markdown-body :deep(blockquote) {
  margin: 0.4em 0;
  padding: 0.3em 0.8em;
  border-left: 3px solid var(--color-primary-500);
  background: var(--color-bg-tertiary);
  border-radius: 0 6px 6px 0;
  color: var(--color-text-secondary);
}

/* 删除线 */
.markdown-body :deep(del) {
  color: var(--color-text-tertiary);
}

/* 分隔线 */
.markdown-body :deep(hr) {
  margin: 0.6em 0;
  border: none;
  border-top: 1px solid var(--color-border-subtle);
}

/* ── ::clarify 快速回复按钮 (C6.2 窄侧栏 + 双主题) ── */
.clarify-options {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 8px;
}

.clarify-option-btn {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 8px 12px;
  border-radius: 8px;
  border: 1px solid var(--color-border-subtle);
  background: var(--color-bg-input);
  color: var(--color-text-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, transform 0.15s;
  text-align: left;
}

.clarify-option-btn:hover {
  background: var(--color-bg-input-hover, var(--color-bg-tertiary));
  border-color: var(--color-primary-500);
  transform: translateX(2px);
}

.clarify-option-btn:active {
  transform: translateX(0);
}

.clarify-option-text {
  flex: 1;
  line-height: 1.45;
  word-break: break-word;
  color: var(--color-text-primary);
}

.clarify-option-arrow {
  flex-shrink: 0;
  color: var(--color-primary-400);
  transition: transform 0.15s;
  display: flex;
  align-items: center;
}

.clarify-option-btn:hover .clarify-option-arrow {
  transform: translateX(3px);
}

/* ── ::proposal 参数修改审批卡 (窄侧栏 + 双主题) ── */
.proposal-card {
  margin-top: 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 10px;
  background: var(--color-bg-input);
  overflow: hidden;
  max-height: 420px;
  overflow-y: auto;
}

.proposal-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: var(--color-bg-elevated);
  border-bottom: 1px solid var(--color-border-subtle);
}

.proposal-icon {
  color: var(--color-primary-500);
  flex-shrink: 0;
}

.proposal-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.proposal-summary {
  padding: 8px 12px;
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.5;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-bg-elevated);
}

.proposal-changes {
  padding: 6px 0;
}

.proposal-change-row {
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border-subtle);
}

.proposal-change-row:last-child {
  border-bottom: none;
}

.proposal-change-field {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}

.proposal-change-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
  flex-shrink: 0;
}

.proposal-change-values {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.proposal-old-value {
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 11px;
  background: color-mix(in srgb, var(--color-error-500) 12%, transparent);
  color: var(--color-text-tertiary);
  text-decoration: line-through;
  word-break: break-word;
  font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace;
}

.proposal-arrow-icon {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.proposal-new-value {
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 11px;
  background: color-mix(in srgb, var(--color-success-500) 12%, transparent);
  color: var(--color-text-primary);
  word-break: break-word;
  font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace;
}

.proposal-change-reason {
  font-size: 12px;
  color: var(--color-text-tertiary);
  line-height: 1.4;
}

.proposal-actions {
  display: flex;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--color-border-subtle);
}

.proposal-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid transparent;
}

.proposal-btn-apply {
  background: color-mix(in srgb, var(--color-success-500) 15%, transparent);
  border-color: color-mix(in srgb, var(--color-success-500) 30%, transparent);
  color: var(--color-success-600);
}

.proposal-btn-apply:hover {
  background: color-mix(in srgb, var(--color-success-500) 25%, transparent);
  border-color: color-mix(in srgb, var(--color-success-500) 50%, transparent);
}

.proposal-btn-reject {
  background: transparent;
  border-color: var(--color-border-subtle);
  color: var(--color-text-tertiary);
}

.proposal-btn-reject:hover {
  background: color-mix(in srgb, var(--color-error-500) 10%, transparent);
  border-color: color-mix(in srgb, var(--color-error-500) 30%, transparent);
  color: var(--color-error-400);
}

.proposal-btn-refine {
  background: transparent;
  border-color: var(--color-border-subtle);
  color: var(--color-text-secondary);
  margin-left: auto;
}

.proposal-btn-refine:hover {
  background: var(--color-bg-input-hover, var(--color-bg-tertiary));
  border-color: var(--color-primary-500);
  color: var(--color-primary-500);
}

/* 修改意见内联输入 */
.proposal-refine-row {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px 10px;
  border-top: 1px solid var(--color-border-subtle);
}

.proposal-refine-input {
  flex: 1;
  padding: 6px 10px;
  border: 1px solid var(--color-border-default);
  border-radius: 6px;
  font-size: 12px;
  color: var(--color-text-primary);
  background: var(--color-bg-elevated);
  outline: none;
  transition: border-color 0.15s;
}

.proposal-refine-input:focus {
  border-color: var(--color-primary-500);
}

.proposal-refine-input::placeholder {
  color: var(--color-text-quaternary);
}

.proposal-refine-send {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: var(--color-bg-input);
  color: var(--color-primary-500);
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.proposal-refine-send:hover:not(:disabled) {
  background: var(--color-primary-500);
  color: var(--color-text-inverse);
  border-color: var(--color-primary-500);
}

.proposal-refine-send:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

/* ::proposal 已应用/已拒绝/自动应用 — 可展开历史详情 */
.proposal-resolved {
  margin-top: 8px;
  border-radius: 6px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-subtle);
  overflow: hidden;
}

.proposal-resolved-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 6px 10px;
  border: none;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s;
}

.proposal-resolved-toggle:hover {
  background: var(--color-bg-elevated);
}

.proposal-chevron {
  margin-left: auto;
  transition: transform 0.2s;
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.proposal-chevron.expanded {
  transform: rotate(180deg);
}

.proposal-resolved-fields-summary {
  color: var(--color-text-primary);
  font-weight: 500;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 展开的只读 proposal 详情 */
.proposal-resolved-details {
  border-top: 1px solid var(--color-border-subtle);
  background: var(--color-bg-elevated);
}

.proposal-auto-applied-undo {
  margin-left: auto;
  padding: 2px 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 4px;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
}

.proposal-auto-applied-undo:hover {
  background: color-mix(in srgb, var(--color-error-500) 10%, transparent);
  border-color: color-mix(in srgb, var(--color-error-500) 30%, transparent);
  color: var(--color-error-400);
}

/* 自动应用规则复选框 (审批卡内) */
.proposal-auto-apply-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px 6px;
  font-size: 11px;
  color: var(--color-text-tertiary);
  cursor: pointer;
  user-select: none;
  transition: color 0.15s;
}

.proposal-auto-apply-toggle:hover {
  color: var(--color-text-secondary);
}

.proposal-auto-apply-toggle input[type="checkbox"] {
  width: 13px;
  height: 13px;
  accent-color: var(--color-primary-500);
  cursor: pointer;
  margin: 0;
}

/* ── 联网搜索结果卡片 ── */

.search-results-card {
  margin-top: 8px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  background: var(--color-bg-input);
  overflow: hidden;
}

.search-toggle-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  background: transparent;
  color: var(--color-text-secondary);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s;
}

.search-toggle-btn:hover {
  background: var(--color-bg-elevated);
}

.search-globe-icon {
  color: var(--color-brand-primary);
  flex-shrink: 0;
}

.search-chevron {
  margin-left: auto;
  transition: transform 0.2s;
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.search-chevron.expanded {
  transform: rotate(180deg);
}

.search-items {
  border-top: 1px solid var(--color-border-subtle);
  padding: 6px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.search-item {
  display: block;
  padding: 8px 10px;
  border-radius: 6px;
  text-decoration: none;
  color: var(--color-text-primary);
  transition: background 0.15s;
}

.search-item:hover {
  background: var(--color-bg-elevated);
}

.search-item-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  font-weight: 500;
}

.search-item-idx {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border-radius: 4px;
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
  font-size: 11px;
  font-weight: 600;
  flex-shrink: 0;
}

.search-item-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-primary);
}

.search-item-ext {
  color: var(--color-text-tertiary);
  flex-shrink: 0;
  opacity: 0;
  transition: opacity 0.15s;
}

.search-item:hover .search-item-ext {
  opacity: 1;
}

.search-item-snippet {
  margin: 4px 0 0 24px;
  font-size: 12px;
  color: var(--color-text-tertiary);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* ── T2: 工具进度卡 ── */

.tool-progress-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tool-progress-card {
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  background: var(--color-bg-input);
  overflow: hidden;
  transition: border-color 0.2s;
}

.tool-progress-card.tool-status-running {
  border-color: var(--color-primary-500, var(--color-brand-primary));
  background: color-mix(in srgb, var(--color-brand-primary) 6%, var(--color-bg-input));
}

.tool-progress-card.tool-status-error {
  border-color: color-mix(in srgb, var(--color-error-500) 40%, transparent);
  background: color-mix(in srgb, var(--color-error-500) 6%, var(--color-bg-input));
}

.tool-card-header {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px 10px;
  border: none;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.15s;
}

.tool-card-header:hover {
  background: var(--color-bg-elevated);
}

.tool-status-icon {
  flex-shrink: 0;
  color: var(--color-text-secondary);
}

.tool-status-icon.tool-done {
  color: var(--color-success-500);
}

.tool-status-icon.tool-error {
  color: var(--color-error-400);
}

.tool-type-icon {
  flex-shrink: 0;
  color: var(--color-text-tertiary);
}

.tool-name {
  font-weight: 500;
  flex-shrink: 0;
}

.tool-status-text {
  flex: 1;
  text-align: left;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.tool-chevron {
  flex-shrink: 0;
  color: var(--color-text-tertiary);
  transition: transform 0.2s;
}

.tool-chevron.expanded {
  transform: rotate(180deg);
}

.tool-card-detail {
  padding: 6px 10px 10px 34px;
  border-top: 1px solid var(--color-border-subtle);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tool-detail-section {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.tool-detail-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.tool-detail-code {
  font-size: 11px;
  padding: 4px 8px;
  border-radius: 4px;
  background: var(--color-bg-tertiary);
  color: var(--color-text-secondary);
  font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, monospace;
  word-break: break-all;
  white-space: pre-wrap;
  max-height: 80px;
  overflow-y: auto;
}

.tool-detail-text {
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.5;
  word-break: break-word;
  max-height: 100px;
  overflow-y: auto;
}

.tool-error-text {
  color: var(--color-error-400);
}

.spin {
  animation: toolSpin 1s linear infinite;
}

@keyframes toolSpin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* ═══════════════════════════════════════════════════════════════
   IR 意图编辑器触发按钮
   ═══════════════════════════════════════════════════════════════ */
.ir-trigger-wrapper {
  margin-top: 10px;
}

.ir-trigger-btn {
  --ir-trigger-accent: var(--color-brand-primary);
  --ir-trigger-accent-hover: var(--color-brand-primary-hover);
  --ir-trigger-accent-soft: var(--color-brand-primary-soft);
  --ir-trigger-warning: var(--color-status-warning);
  --ir-trigger-warning-soft: var(--color-status-warning-soft);
  --ir-trigger-warning-border: var(--color-status-warning-border);

  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 14px;
  background: var(--ir-trigger-accent-soft);
  border: 1px solid var(--ir-trigger-accent);
  border-radius: 9px;
  color: var(--ir-trigger-accent);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  user-select: none;
  line-height: 1.4;
}

.ir-trigger-btn:hover {
  filter: brightness(1.2);
  transform: translateY(-1px);
  box-shadow: 0 2px 8px var(--ir-trigger-accent-soft);
}

.ir-trigger-btn:active {
  transform: translateY(0);
}

.ir-trigger-active {
  background: var(--ir-trigger-accent);
  border-color: var(--ir-trigger-accent-hover);
  color: var(--color-text-on-brand);
  box-shadow: 0 0 0 3px var(--ir-trigger-accent-soft);
}

.ir-pending-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  background: var(--ir-trigger-warning-soft);
  border: 1px solid var(--ir-trigger-warning-border);
  border-radius: 9px;
  font-size: 0.65rem;
  font-weight: 700;
  color: var(--ir-trigger-warning);
  line-height: 1;
}
</style>
