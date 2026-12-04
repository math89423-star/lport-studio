/**
 * 管线队列 Composable — L3 可恢复执行内核
 *
 * 执行主权已从 localStorage 迁回后端数据库状态机：
 * - 只保存 recent_run_ids（string[]）到 localStorage
 * - 页面刷新后通过 /api/workflow-runs API 恢复真实执行状态
 * - running 任务不再被无条件标记为 cancelled
 */
import { ref, computed, onBeforeUnmount } from 'vue'
import type { QueueItem } from '../types'
import { executePipeline, fetchWorkflowRun, fetchNodeRuns, cancelWorkflowRun, pauseWorkflowRun, resumeWorkflowRun, createBreakpoint, fetchBreakpoints } from '../api/pipelineApi'
import { validatePipeline } from '../utils/pipelineValidation'
import { detectComfyUINodes } from '../utils/pipelineComfyUI'
import { autoLayoutNodes } from './useAutoLayout'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'

const STORAGE_KEY = 'pipeline.recent_run_ids'
const MAPPING_KEY = 'pipeline.run_id_mappings'
const MAX_RUN_IDS = 20

function genId(): string {
  return `q-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function cloneDeep<T>(obj: T): T {
  return JSON.parse(JSON.stringify(obj))
}

/** 为队列项重新生成节点/边 ID，防止与草稿 ID 冲突导致 VueFlow 状态泄漏 */
function remapQueueIds(nodes: any[], edges: any[]) {
  const suffix = `_${Date.now().toString(36)}`
  const idMap = new Map<string, string>()
  for (const n of nodes) {
    idMap.set(n.id, `${n.id}${suffix}`)
  }
  const newNodes = nodes.map(n => ({ ...n, id: idMap.get(n.id) ?? n.id }))
  const newEdges = edges.map(e => ({
    ...e,
    id: `${e.id}${suffix}`,
    source: idMap.get(e.source) ?? e.source,
    target: idMap.get(e.target) ?? e.target,
  }))
  return { nodes: newNodes, edges: newEdges, idMap }
}

/** 保存 run_id 列表到 localStorage */
function saveRunIds(ids: string[]) {
  try {
    safeLocalStorage.setItem(STORAGE_KEY, JSON.stringify(ids.slice(0, MAX_RUN_IDS)))
  } catch {
    // 静默失败
  }
}

/** 从 localStorage 读取 run_id 列表 */
function loadRunIds(): string[] {
  try {
    const raw = safeLocalStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    return JSON.parse(raw)
  } catch {
    return []
  }
}

/** 存储 run_id → idMap 映射，用于恢复时反向映射节点 ID */
function saveRunMapping(runId: string, idMap: Record<string, string>) {
  try {
    const mappings = JSON.parse(safeLocalStorage.getItem(MAPPING_KEY) || '{}')
    mappings[runId] = idMap
    // 清理过期映射（保留最近 MAX_RUN_IDS * 2 条）
    const keys = Object.keys(mappings)
    if (keys.length > MAX_RUN_IDS * 2) {
      for (const k of keys.slice(0, keys.length - MAX_RUN_IDS * 2)) {
        delete mappings[k]
      }
    }
    safeLocalStorage.setItem(MAPPING_KEY, JSON.stringify(mappings))
  } catch { /* 静默 */ }
}

function loadRunMapping(runId: string): Record<string, string> | null {
  try {
    const mappings = JSON.parse(safeLocalStorage.getItem(MAPPING_KEY) || '{}')
    return mappings[runId] || null
  } catch { return null }
}

/** 根据 run_id 从后端恢复 QueueItem */
async function restoreItemFromRunId(runId: string): Promise<QueueItem | null> {
  try {
    const run = await fetchWorkflowRun(runId)
    const nodeRuns = await fetchNodeRuns(runId)

    // 映射后端状态到前端 QueueItem 状态
    const statusMap: Record<string, QueueItem['status']> = {
      queued: 'pending',
      running: 'running',
      paused: 'paused',
      completed: 'completed',
      failed: 'failed',
      cancelled: 'cancelled',
    }

    const status = statusMap[run.status] || 'failed'
    const phase = run.status === 'running' ? 'executing'
      : run.status === 'paused' ? null
      : null

    // 从 node_runs 提取每个节点的输出和状态，重建 VueFlow 兼容格式
    let nodes = (run.nodes_json || []).map((n: any) => {
      const nr = nodeRuns.find((nr: any) => nr.node_id === n.id)
      const d = n.data || {}
      return {
        id: n.id,
        type: 'custom',  // VueFlow 注册的节点类型
        position: n.position || { x: 0, y: 0 },
        data: {
          // 从 _ 前缀元数据恢复渲染字段
          label: d._label || d._nodeType || n.type || 'Node',
          nodeType: d._nodeType || n.type,
          category: d._category || 'plugin',
          inputs: d._inputs || [],
          outputs: d._outputs || [],
          pinnedParams: d._pinnedParams || [],
          icon: d._icon,
          description: d._description,
          // 执行参数（过滤掉 _ 前缀的内部字段）
          params: Object.fromEntries(
            Object.entries(d).filter(([k]) => !k.startsWith('_'))
          ),
          // 执行结果
          status: nr ? _mapNodeStatus(nr.status) : 'idle',
          result: nr?.output_snapshot ?? undefined,
          error: nr?.error_code ? `${nr.error_code}: ${nr.failure_reason}` : undefined,
        },
      }
    })

    let edges = (run.edges_json || []).map((e: any) => ({
      id: e.id || `${e.from}-${e.to}`,
      source: e.from || e.source,
      target: e.to || e.target,
      sourceHandle: e.sourceHandle ?? null,
      targetHandle: e.targetHandle ?? null,
    }))

    // 尝试从 localStorage 加载原始 idMap（enqueue 时存储的 originalId → remappedId）
    // 如果存在，直接用于反向映射，避免对已重映射的 ID 二次加后缀
    const storedMapping = loadRunMapping(runId)
    let reverseMap: Record<string, string>
    if (storedMapping) {
      // nodes_json 中的 ID 已经是第一次 remap 后的 ID，不需再次 remap
      reverseMap = {}
      for (const [original, remapped] of Object.entries(storedMapping)) {
        reverseMap[remapped] = original
      }
    } else {
      // 向后兼容：旧数据没有存储 mapping，仍走 remap 路径
      const { nodes: remappedNodes, edges: remappedEdges, idMap } = remapQueueIds(nodes, edges)
      nodes = remappedNodes
      edges = remappedEdges
      reverseMap = {}
      idMap.forEach((remapped, original) => { reverseMap[remapped] = original })
    }

    // 旧数据可能缺失 position，所有节点堆在 {0,0} — 自动布局修复
    if (nodes.length > 1 && nodes.every((n: any) => n.position.x === 0 && n.position.y === 0)) {
      nodes = autoLayoutNodes(nodes, edges)
    }

    return {
      id: `recovered-${runId.slice(0, 8)}`,
      name: `Recovered ${runId.slice(0, 8)}`,
      status,
      phase: phase as QueueItem['phase'],
      nodes,
      edges,
      config: { nodes: run.nodes_json || [], edges: run.edges_json || [] },
      result: status === 'completed'
        ? { success: true, data: { results: _buildResults(nodeRuns) } }
        : status === 'failed'
          ? { success: false, error: nodeRuns.find((nr: any) => nr.status === 'failed')?.failure_reason ?? undefined }
          : null,
      error: status === 'failed'
        ? nodeRuns.find((nr: any) => nr.status === 'failed')?.failure_reason || null
        : null,
      hasComfyUI: false,
      comfyuiInstanceIds: [],
      createdAt: run.created_at ? new Date(run.created_at).getTime() : Date.now(),
      startedAt: run.started_at ? new Date(run.started_at).getTime() : null,
      completedAt: run.completed_at ? new Date(run.completed_at).getTime() : null,
      runId: runId,
      idMap: reverseMap,
    }
  } catch {
    // API 不可用或 run 不存在
    return null
  }
}

function _mapNodeStatus(s: string): string {
  switch (s) {
    case 'queued': return 'queued'
    case 'running': return 'running'
    case 'completed': return 'success'
    case 'failed': return 'error'
    case 'skipped': return 'skipped'
    default: return 'idle'
  }
}

function _buildResults(nodeRuns: any[]): Record<string, any> {
  const results: Record<string, any> = {}
  for (const nr of nodeRuns) {
    if (nr.status === 'completed') {
      results[nr.node_id] = {
        node_id: nr.node_id,
        type: nr.node_type,
        output: nr.output_snapshot,
      }
    }
  }
  return results
}

export interface QueueCallbacks {
  onItemStarted?: (item: QueueItem) => void
  onItemCompleted?: (item: QueueItem) => void
  /** 页面刷新后历史队列项恢复完毕 */
  onItemsRestored?: (items: QueueItem[]) => void
}

export function usePipelineQueue(callbacks?: QueueCallbacks) {
  const items = ref<QueueItem[]>([])
  const activeItemId = ref<string | null>(null)
  const isProcessing = ref(false)

  let abortController: AbortController | null = null
  let taskCounter = 0

  // 异步恢复历史任务
  _restoreFromStorage()

  async function _restoreFromStorage() {
    const runIds = loadRunIds()
    if (runIds.length === 0) return

    const restored: QueueItem[] = []
    for (const rid of runIds) {
      const item = await restoreItemFromRunId(rid)
      if (item) restored.push(item)
    }

    // 合并恢复项到现有队列，防止覆盖用户在恢复期间新增的任务
    const existingIds = new Set(items.value.map(i => i.id))
    for (const item of restored) {
      if (!existingIds.has(item.id)) {
        items.value = [...items.value, item]
      }
    }
    taskCounter = items.value.length

    if (restored.length > 0) {
      callbacks?.onItemsRestored?.(restored)
    }

    // 恢复后对 running 状态的任务启动后台轮询（processNext 只捡 pending）
    for (const item of restored) {
      if (item.status === 'running' && item.runId) {
        _pollRestoredItem(item)
      }
    }
  }

  /** 对页面刷新后恢复的 running 任务持续轮询直至终态 */
  async function _pollRestoredItem(item: QueueItem) {
    const runId = item.runId!
    const POLL_INTERVAL = 1500
    const MAX_DURATION = 30 * 60 * 1000
    const startTime = Date.now()

    while (true) {
      // 检查任务是否已被移除
      if (!items.value.find(i => i.id === item.id)) return

      if (Date.now() - startTime > MAX_DURATION) {
        try { await cancelWorkflowRun(runId) } catch { /* 静默 */ }
        item.status = 'failed'
        item.phase = null
        item.error = '执行超时（30 分钟）'
        item.completedAt = Date.now()
        return
      }

      try {
        const [nodeRuns, workflowRun] = await Promise.all([
          fetchNodeRuns(runId),
          fetchWorkflowRun(runId),
        ])

        item.nodes = item.nodes.map((n: any) => {
          const nr = nodeRuns.find((nr: any) => nr.node_id === n.id)
          if (!nr) return n
          return {
            ...n,
            data: {
              ...n.data,
              status: _mapNodeStatus(nr.status),
              result: nr.output_snapshot ?? n.data.result,
              error: nr.error_code ? `${nr.error_code}: ${nr.failure_reason}` : undefined,
            },
          }
        })

        // Phase 6: 检测 paused 状态（恢复后立即反映）
        if (workflowRun.status === 'paused') {
          item.status = 'paused'
          item.phase = null
          item.pausedNodeId = (workflowRun as any).paused_at_node_id || null
          item.pauseReason = (workflowRun as any).pause_reason || null
          return
        }

        const terminalStatuses = ['completed', 'failed', 'cancelled']
        if (terminalStatuses.includes(workflowRun.status)) {
          item.status = workflowRun.status === 'completed' ? 'completed' : 'failed'
          item.phase = null
          if (workflowRun.status === 'failed') {
            const failedNode = nodeRuns.find((nr: any) => nr.status === 'failed')
            item.error = failedNode?.failure_reason || '管线执行失败'
          }
          item.result = {
            success: workflowRun.status === 'completed',
            data: { run_id: runId, results: _buildResults(nodeRuns) },
          }
          item.completedAt = Date.now()
          return
        }
      } catch (pollErr: any) {
        if (pollErr?.code === 'ERR_CANCELED' || pollErr?.name === 'CanceledError') continue
        console.error('[PipelineQueue] 恢复轮询失败:', pollErr)
      }

      await new Promise(resolve => setTimeout(resolve, POLL_INTERVAL))
    }
  }

  const activeItem = computed(() =>
    items.value.find(i => i.id === activeItemId.value) || null
  )

  const pendingCount = computed(() =>
    items.value.filter(i => i.status === 'pending').length
  )

  const runningCount = computed(() =>
    items.value.filter(i => i.status === 'running').length
  )

  function enqueue(nodes: any[], edges: any[]): string | null {
    // 过滤孤立节点：只发送至少有一条边连接的节点
    const connectedIds = new Set<string>()
    for (const edge of edges) {
      connectedIds.add(edge.source)
      connectedIds.add(edge.target)
    }
    const connectedNodes = nodes.filter((n: any) => connectedIds.has(n.id))

    const validation = validatePipeline(connectedNodes, edges)
    if (!validation.valid) {
      console.warn('[PipelineQueue] Validation failed:', validation.error)
      return null
    }

    const { hasComfyUI, instanceIds } = detectComfyUINodes(connectedNodes)

    // 重新生成节点/边 ID，防止与草稿共享 ID 导致 VueFlow 跨标签状态泄漏
    const cloned = { nodes: cloneDeep(connectedNodes), edges: cloneDeep(edges) }
    const { nodes: qiNodes, edges: qiEdges, idMap: forwardMap } = remapQueueIds(cloned.nodes, cloned.edges)

    // 构建反向映射（remappedId → originalId），用于完成后回填草稿节点结果
    const reverseMap: Record<string, string> = {}
    forwardMap.forEach((remapped, original) => { reverseMap[remapped] = original })

    taskCounter++
    const item: QueueItem = {
      id: genId(),
      name: `Task ${taskCounter}`,
      status: 'pending',
      phase: 'queued',
      nodes: qiNodes,
      edges: qiEdges,
      config: buildConfig(qiNodes, qiEdges),
      result: null,
      error: null,
      hasComfyUI,
      comfyuiInstanceIds: instanceIds,
      createdAt: Date.now(),
      startedAt: null,
      completedAt: null,
      runId: null,
      idMap: reverseMap,
      _forwardMap: Object.fromEntries(forwardMap),
    } as QueueItem & { _forwardMap: Record<string, string> }

    items.value = [item, ...items.value]
    processNext()
    return item.id
  }

  function buildConfig(nodes: any[], edges: any[]) {
    return {
      nodes: nodes.map((node: any) => ({
        id: node.id,
        type: node.data?.nodeType || node.type,
        position: node.position,
        data: {
          // 执行引擎需要的参数值
          ...(node.data?.params ?? {}),
          // 恢复渲染所需的元数据（_ 前缀避免与参数名冲突）
          _label: node.data?.label,
          _nodeType: node.data?.nodeType,
          _category: node.data?.category,
          _inputs: node.data?.inputs,
          _outputs: node.data?.outputs,
          _pinnedParams: node.data?.pinnedParams,
          _icon: node.data?.icon,
          _description: node.data?.description || node.data?.customDescription,
        },
      })),
      edges: edges.map((edge: any) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourceHandle ?? null,
        targetHandle: edge.targetHandle ?? null,
      })),
    }
  }

  async function processNext() {
    if (isProcessing.value) return
    isProcessing.value = true

    while (true) {
      const nextIdx = items.value.findIndex(i => i.status === 'pending')
      if (nextIdx === -1) break

      const item = items.value[nextIdx]
      item.status = 'running'
      item.phase = 'executing'
      item.startedAt = Date.now()

      // 标记所有节点为 queued（等待后端调度）
      item.nodes = item.nodes.map((n: any) => ({
        ...n,
        data: { ...n.data, status: 'queued', result: undefined },
      }))

      callbacks?.onItemStarted?.(item)

      abortController = new AbortController()

      try {
        // Phase 1: 提交管线 → 立即获取 run_id
        const submitResult = await executePipeline(item.config, {
          signal: abortController.signal,
        })

        if (!submitResult.success) {
          item.status = 'failed'
          item.phase = null
          item.error = submitResult.error || null
          console.error('[PipelineQueue] 提交失败:', item.name, submitResult.error)
          item.completedAt = Date.now()
          callbacks?.onItemCompleted?.(item)
          continue
        }

        const runId = submitResult.data?.run_id
        if (!runId) {
          item.status = 'failed'
          item.phase = null
          item.error = '后端未返回 run_id'
          console.error('[PipelineQueue] 未收到 run_id:', item.name)
          item.completedAt = Date.now()
          callbacks?.onItemCompleted?.(item)
          continue
        }

        item.runId = runId
        item.name = `#${taskCounter} · ${runId.slice(0, 8)}`
        const runIds = loadRunIds()
        runIds.unshift(runId)
        saveRunIds(runIds)
        // 存储原始ID→重映射ID的映射，供页面刷新后恢复时反向查找
        const fwd = (item as any)._forwardMap
        if (fwd) saveRunMapping(runId, fwd)

        console.log('[PipelineQueue] 已提交后台执行 | runId:', runId)

        // Phase 2: 轮询节点状态（1500ms / 30min 上限）
        const POLL_INTERVAL = 1500
        const MAX_DURATION = 30 * 60 * 1000
        const startTime = Date.now()

        while (true) {
          if (abortController?.signal.aborted) {
            try { await cancelWorkflowRun(runId) } catch { /* 静默 */ }
            item.status = 'cancelled'
            item.phase = null
            item.error = '已取消'
            break
          }

          if (Date.now() - startTime > MAX_DURATION) {
            try { await cancelWorkflowRun(runId) } catch { /* 静默 */ }
            item.status = 'failed'
            item.phase = null
            item.error = '执行超时（30 分钟）'
            break
          }

          try {
            const [nodeRuns, workflowRun] = await Promise.all([
              fetchNodeRuns(runId),
              fetchWorkflowRun(runId),
            ])

            // 逐节点更新状态和中间产物
            item.nodes = item.nodes.map((n: any) => {
              const nr = nodeRuns.find((nr: any) => nr.node_id === n.id)
              if (!nr) return n
              return {
                ...n,
                data: {
                  ...n.data,
                  status: _mapNodeStatus(nr.status),
                  result: nr.output_snapshot ?? n.data.result,
                  error: nr.error_code ? `${nr.error_code}: ${nr.failure_reason}` : undefined,
                },
              }
            })

            // Phase 6: 同步 paused 状态
            if (workflowRun.status === 'paused') {
              item.status = 'paused'
              item.phase = null
              item.pausedNodeId = (workflowRun as any).paused_at_node_id || null
              item.pauseReason = (workflowRun as any).pause_reason || null
              // paused 不是终态 — 停止轮询，等待用户 resume
              return
            }

            // 终态检查
            const terminalStatuses = ['completed', 'failed', 'cancelled']
            if (terminalStatuses.includes(workflowRun.status)) {
              item.status = workflowRun.status === 'completed' ? 'completed' : 'failed'
              item.phase = null
              if (workflowRun.status === 'failed') {
                const failedNode = nodeRuns.find((nr: any) => nr.status === 'failed')
                item.error = failedNode?.failure_reason || '管线执行失败'
              }
              item.result = {
                success: workflowRun.status === 'completed',
                data: { run_id: runId, results: _buildResults(nodeRuns) },
              }
              console.log('[PipelineQueue] 执行终态:', workflowRun.status, 'runId:', runId)
              break
            }
          } catch (pollErr: any) {
            if (pollErr?.code === 'ERR_CANCELED' || pollErr?.name === 'CanceledError') {
              continue
            }
            console.error('[PipelineQueue] 轮询失败，继续重试:', pollErr)
          }

          await new Promise(resolve => setTimeout(resolve, POLL_INTERVAL))
        }
      } catch (err: any) {
        if (abortController?.signal.aborted) {
          item.status = 'cancelled'
          item.phase = null
          item.error = '已取消'
        } else {
          item.status = 'failed'
          item.phase = null
          item.error = err?.message || String(err)
          console.error('[PipelineQueue] 执行失败:', item.name, err)
        }
      } finally {
        item.completedAt = Date.now()
        abortController = null
        callbacks?.onItemCompleted?.(item)
      }
    }

    isProcessing.value = false
  }

  function pauseItem(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || item.status !== 'pending') return
    item.status = 'paused'
    item.phase = null
  }

  function resumeItem(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || item.status !== 'paused') return
    item.status = 'pending'
    item.phase = 'queued'
    processNext()
  }

  async function cancelItem(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item) return

    if (item.status === 'running') {
      abortController?.abort()
      // 尝试后端取消
      if (item.runId) {
        try { await cancelWorkflowRun(item.runId) } catch { /* 静默 */ }
      }
    } else if (item.status === 'pending') {
      item.status = 'cancelled'
      item.phase = null
      item.error = '已取消'
    }
  }

  function removeItem(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (item?.status === 'running') {
      abortController?.abort()
    }
    // 清理 localStorage 中的 run_id，防止刷新后恢复已删除任务
    if (item?.runId) {
      const runIds = loadRunIds()
      saveRunIds(runIds.filter(id => id !== item.runId))
    }
    items.value = items.value.filter(i => i.id !== itemId)
    if (activeItemId.value === itemId) {
      activeItemId.value = null
    }
  }

  function clearCompleted() {
    // 清理被清除项的 run_id，防止刷新后恢复
    const removed = items.value.filter(
      i => i.status !== 'pending' && i.status !== 'running'
    )
    const removedRunIds = new Set(removed.map(i => i.runId).filter(Boolean) as string[])
    if (removedRunIds.size > 0) {
      const runIds = loadRunIds()
      saveRunIds(runIds.filter(id => !removedRunIds.has(id)))
    }
    items.value = items.value.filter(
      i => i.status === 'pending' || i.status === 'running'
    )
  }

  function retryItem(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item) return
    if (item.status === 'running' || item.status === 'pending') return

    // 清除旧执行状态 + 重设 ID，防止与源队列项 ID 冲突
    const cloned = cloneDeep(item)
    cloned.nodes = cloned.nodes.map((n: any) => ({
      ...n,
      data: { ...n.data, status: 'idle', result: undefined, error: undefined },
    }))
    const { nodes: retryNodes, edges: retryEdges } = remapQueueIds(cloned.nodes, cloned.edges)

    taskCounter++
    const retry: QueueItem = {
      ...cloned,
      id: genId(),
      name: `${item.name} (重试)`,
      status: 'pending',
      phase: 'queued',
      nodes: retryNodes,
      edges: retryEdges,
      config: buildConfig(retryNodes, retryEdges),
      result: null,
      error: null,
      runId: null,
      createdAt: Date.now(),
      startedAt: null,
      completedAt: null,
    }

    items.value = [retry, ...items.value]
    processNext()
  }

  function cleanup() {
    if (abortController) {
      abortController.abort()
      abortController = null
    }
    isProcessing.value = false
  }

  function onBeforeUnload() {
    if (abortController) abortController.abort()
  }

  window.addEventListener('beforeunload', onBeforeUnload)
  onBeforeUnmount(() => {
    window.removeEventListener('beforeunload', onBeforeUnload)
    cleanup()
  })

  function getPhaseLabel(item: QueueItem): string {
    switch (item.phase) {
      case 'queued': return '排队中...'
      case 'executing':
        return item.hasComfyUI
          ? '正在执行，任务包含 ComfyUI 生成节点，等待 GPU 资源中...'
          : '正在执行管线...'
      case 'waiting_comfyui': return '正在 ComfyUI 中等待生成...'
      default:
        switch (item.status) {
          case 'pending': return '等待执行'
          case 'completed': return '已完成'
          case 'failed': return '执行失败'
          case 'cancelled': return '已取消'
          default: return ''
        }
    }
  }

  // ── Phase 6: Execution Control Plane methods ──────────────────────

  /** 暂停正在执行的 run（后端 API） */
  async function pauseExecution(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || item.status !== 'running' || !item.runId) return
    try {
      await pauseWorkflowRun(item.runId)
      item.status = 'paused'
      item.phase = null
    } catch (e: any) {
      console.error('pauseExecution failed:', e)
    }
  }

  /** 续跑 paused 的 run（后端 API） */
  async function resumeExecution(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || item.status !== 'paused' || !item.runId) return
    try {
      await resumeWorkflowRun(item.runId)
      item.status = 'running'
      item.phase = 'executing'
      // 恢复轮询
      _pollRestoredItem(item)
    } catch (e: any) {
      console.error('resumeExecution failed:', e)
    }
  }

  /** 重跑 paused 节点（后端 API → 标记 stale → resume 触发重跑） */
  async function rerunPausedNode(itemId: string, nodeId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || item.status !== 'paused' || !item.runId) return
    try {
      const axios = await import('axios')
      await axios.default.post(
        `/api/workflow-runs/${item.runId}/checkpoints/${nodeId}/rerun`,
        { base_revision: 0 }
      )
      // 然后续跑
      await resumeWorkflowRun(item.runId)
      item.status = 'running'
      item.phase = 'executing'
      _pollRestoredItem(item)
    } catch (e: any) {
      console.error('rerunPausedNode failed:', e)
    }
  }

  /** 中止执行中的 run */
  async function abortExecution(itemId: string) {
    const item = items.value.find(i => i.id === itemId)
    if (!item || !item.runId) return
    if (item.status === 'running') {
      abortController?.abort()
    }
    try {
      await cancelWorkflowRun(item.runId)
      item.status = 'cancelled'
      item.phase = null
    } catch (e: any) {
      console.error('abortExecution failed:', e)
    }
  }

  /** 批量创建断点（在 runPipeline 前调用） */
  async function syncBreakpoints(runId: string, nodeIds: string[]) {
    try {
      await Promise.all(nodeIds.map(nid => createBreakpoint(runId, nid)))
    } catch (e: any) {
      console.error('syncBreakpoints failed:', e)
    }
  }

  /** 加载 run 的断点列表 */
  async function loadBreakpoints(runId: string): Promise<string[]> {
    try {
      const bps = await fetchBreakpoints(runId)
      return bps.filter(b => b.active).map(b => b.node_id)
    } catch {
      return []
    }
  }

  return {
    items,
    activeItemId,
    activeItem,
    isProcessing,
    pendingCount,
    runningCount,
    enqueue,
    pauseItem,
    resumeItem,
    cancelItem,
    removeItem,
    clearCompleted,
    retryItem,
    getPhaseLabel,
    // Execution control
    pauseExecution,
    resumeExecution,
    rerunPausedNode,
    abortExecution,
    syncBreakpoints,
    loadBreakpoints,
  }
}
