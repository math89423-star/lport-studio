// shared/copilot/proposalStatusStore.ts — proposal 状态持久化 (localStorage)
//
// proposalStatus 在 MessageList.vue 中是组件内 reactive，组件卸载即丢失。
// Creative 页 ChatWorkspace 为 Teleport overlay，关闭 copilotVisible 时
// 整个组件树销毁，重建后所有 ::proposal 回到 pending。
//
// 本模块提供跨组件生命周期的 proposal 状态持久化，仿 autoApplyStore.ts 模式。
//
// 纯模块 (非 Vue composable)，无响应式依赖 — 状态只在交互点读写。

interface ProposalStatusEntry {
  messageId: string
  sessionId: string
  status: 'applied' | 'rejected' | 'auto-applied'
  timestamp: number
}

const STORAGE_KEY = 'copilot_proposal_statuses'
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000 // 30 天

function loadAll(): ProposalStatusEntry[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed
  } catch {
    return []
  }
}

function saveAll(entries: ProposalStatusEntry[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries))
  } catch {
    // localStorage 满或不可用 — 静默降级, 不影响 proposal 的正常使用
  }
}

export const proposalStatusStore = {
  /** 获取某条消息的持久化状态。未找到返回 null。 */
  get(sessionId: string, messageId: string): 'applied' | 'rejected' | 'auto-applied' | null {
    const entries = loadAll()
    const entry = entries.find(
      e => e.sessionId === sessionId && e.messageId === messageId,
    )
    return entry?.status ?? null
  },

  /** 持久化某条消息的 proposal 状态 (覆盖同 sessionId+messageId 的旧记录)。 */
  set(
    sessionId: string,
    messageId: string,
    status: 'applied' | 'rejected' | 'auto-applied',
  ): void {
    const entries = loadAll().filter(
      e => !(e.sessionId === sessionId && e.messageId === messageId),
    )
    entries.push({ messageId, sessionId, status, timestamp: Date.now() })
    saveAll(entries)
  },

  /** 删除超过 30 天的旧记录，控制 localStorage 体积。 */
  prune(): void {
    const cutoff = Date.now() - MAX_AGE_MS
    const entries = loadAll().filter(e => e.timestamp > cutoff)
    if (entries.length < loadAll().length) {
      saveAll(entries)
    }
  },
}

// ── Blueprint 状态持久化 (独立 key, 模式与 proposal 相同) ──

interface BlueprintStatusEntry {
  messageId: string
  sessionId: string
  status: 'applied' | 'rejected'
  timestamp: number
}

const BP_STORAGE_KEY = 'copilot_blueprint_statuses'

function bpLoadAll(): BlueprintStatusEntry[] {
  try {
    const raw = localStorage.getItem(BP_STORAGE_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed
  } catch {
    return []
  }
}

function bpSaveAll(entries: BlueprintStatusEntry[]): void {
  try {
    localStorage.setItem(BP_STORAGE_KEY, JSON.stringify(entries))
  } catch {
    // localStorage 满或不可用 — 静默降级
  }
}

export const blueprintStatusStore = {
  get(sessionId: string, messageId: string): 'applied' | 'rejected' | null {
    const entries = bpLoadAll()
    const entry = entries.find(
      e => e.sessionId === sessionId && e.messageId === messageId,
    )
    return entry?.status ?? null
  },

  set(
    sessionId: string,
    messageId: string,
    status: 'applied' | 'rejected',
  ): void {
    const entries = bpLoadAll().filter(
      e => !(e.sessionId === sessionId && e.messageId === messageId),
    )
    entries.push({ messageId, sessionId, status, timestamp: Date.now() })
    bpSaveAll(entries)
  },

  prune(): void {
    const cutoff = Date.now() - MAX_AGE_MS
    const entries = bpLoadAll().filter(e => e.timestamp > cutoff)
    if (entries.length < bpLoadAll().length) {
      bpSaveAll(entries)
    }
  },
}
