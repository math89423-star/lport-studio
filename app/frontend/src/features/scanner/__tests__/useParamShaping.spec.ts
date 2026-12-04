/**
 * useParamShaping 单元测试
 * 测试参数可见性、分组、排序、锁定等纯逻辑
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { ref } from 'vue'
import { useParamShaping } from '../composables/useParamShaping'
import type { WorkflowJSON } from '../types'

// Mock useNotify — hideParam/showAllHiddenParams 等需要 confirm/notify
vi.mock('@/composables/useNotify', () => ({
  useNotify: () => ({
    success: vi.fn(), error: vi.fn(), warning: vi.fn(),
    info: vi.fn(), confirm: vi.fn(() => Promise.resolve(true)),
    confirmDelete: vi.fn(() => Promise.resolve(true)),
  }),
}))

function makeWorkflow(): WorkflowJSON {
  return {
    '3': { class_type: 'CheckpointLoaderSimple', inputs: { ckpt_name: 'model.safetensors' } },
    '5': { class_type: 'CLIPTextEncode', inputs: { text: 'masterpiece' } },
    '7': { class_type: 'KSampler', inputs: { seed: 123, steps: 20, cfg: 7.0 } },
  }
}

function makeParams() {
  return [
    { key: 'ckpt', label: '模型', type: 'text', default: '', inject: [{ node_id: '3', field: 'ckpt_name' }], hidden: false, locked: false },
    { key: 'prompt', label: '提示词', type: 'text', default: '', inject: [{ node_id: '5', field: 'text' }], hidden: false, locked: false },
    { key: 'steps', label: '步数', type: 'slider', default: 20, inject: [{ node_id: '7', field: 'steps' }], hidden: false, locked: false },
    { key: 'cfg', label: 'CFG', type: 'slider', default: 7.0, inject: [{ node_id: '7', field: 'cfg' }], hidden: true, locked: true },
    { key: 'seed', label: '种子', type: 'seed', default: 0, inject: [{ node_id: '7', field: 'seed' }], hidden: false, locked: false },
  ]
}

describe('useParamShaping', () => {
  let workflow: ReturnType<typeof ref<WorkflowJSON | null>>
  let params: ReturnType<typeof ref<any[]>>
  let shaper: ReturnType<typeof useParamShaping>

  beforeEach(() => {
    workflow = ref<WorkflowJSON | null>(makeWorkflow())
    params = ref<any[]>(makeParams())
    shaper = useParamShaping(workflow as any)
    shaper.exposedParams.value = JSON.parse(JSON.stringify(makeParams()))
    shaper.topologicalOrder.value = ['3', '5', '7']
  })

  // ── groupedParams ──────────────────────────────
  describe('groupedParams', () => {
    it('按节点 ID 分组参数', () => {
      expect(shaper.groupedParams.value).toHaveLength(3)
      expect(shaper.groupedParams.value[0].nodeId).toBe('3')
      expect(shaper.groupedParams.value[0].params).toHaveLength(1)
      expect(shaper.groupedParams.value[2].params).toHaveLength(3) // node 7 has steps,cfg,seed
    })

    it('包含 isHidden 标记', () => {
      const node7 = shaper.groupedParams.value.find(g => g.nodeId === '7')
      const cfg = node7!.params.find(p => p.key === 'cfg')
      expect(cfg!.isHidden).toBe(true)
    })
  })

  // ── hiddenParams ───────────────────────────────
  describe('hiddenParams', () => {
    it('只返回 hidden=true 的参数', () => {
      expect(shaper.hiddenParams.value).toHaveLength(1)
      expect(shaper.hiddenParams.value[0].key).toBe('cfg')
    })
  })

  // ── sortedExposedParams ────────────────────────
  describe('sortedExposedParams', () => {
    it('排除隐藏参数，按拓扑排序', () => {
      const sorted = shaper.sortedExposedParams.value
      expect(sorted).toHaveLength(4) // 5 total - 1 hidden(cfg)
      expect(sorted[0].key).toBe('ckpt')
      expect(sorted[1].key).toBe('prompt')
    })

    it('无拓扑排序时按原始顺序', () => {
      shaper.topologicalOrder.value = []
      const sorted = shaper.sortedExposedParams.value
      expect(sorted).toHaveLength(4)
    })
  })

  // ── hideParam ──────────────────────────────────
  describe('hideParam', () => {
    it('隐藏指定索引的参数', async () => {
      // sortedExposedParams 中第一项是 ckpt
      const sorted = shaper.sortedExposedParams.value
      const idx = sorted.findIndex(p => p.key === 'ckpt')
      await shaper.hideParam(idx)
      // ckpt 现在应该在 hiddenParams 中
      expect(shaper.hiddenParams.value.some(p => p.key === 'ckpt')).toBe(true)
    })
  })

  // ── showHiddenParam ────────────────────────────
  describe('showHiddenParam', () => {
    it('恢复隐藏的参数', () => {
      const cfg = shaper.exposedParams.value.find(p => p.key === 'cfg')
      expect(cfg!.hidden).toBe(true)
      shaper.showHiddenParam(cfg)
      expect(shaper.exposedParams.value.find(p => p.key === 'cfg')!.hidden).toBe(false)
    })
  })

  // ── toggleLockParam ────────────────────────────
  describe('toggleLockParam', () => {
    it('切换参数锁定状态', () => {
      const steps = shaper.exposedParams.value.find(p => p.key === 'steps')
      expect(steps!.locked).toBe(false)
      shaper.toggleLockParam(steps)
      expect(shaper.exposedParams.value.find(p => p.key === 'steps')!.locked).toBe(true)
      shaper.toggleLockParam(steps)
      expect(shaper.exposedParams.value.find(p => p.key === 'steps')!.locked).toBe(false)
    })
  })

  // ── selectedNodeParams ─────────────────────────
  describe('selectedNodeParams', () => {
    it('返回选中节点的所有参数', () => {
      shaper.selectedNodeId.value = '7'
      expect(shaper.selectedNodeParams.value).toHaveLength(3)
    })

    it('visible 过滤隐藏参数', () => {
      shaper.selectedNodeId.value = '7'
      expect(shaper.selectedNodeVisibleParams.value).toHaveLength(2) // steps, seed
      expect(shaper.selectedNodeHiddenParams.value).toHaveLength(1)  // cfg
    })

    it('无选中节点时返回空数组', () => {
      shaper.selectedNodeId.value = null
      expect(shaper.selectedNodeParams.value).toHaveLength(0)
    })
  })

  // ── addParam ───────────────────────────────────
  describe('addParam', () => {
    it('添加空白参数', () => {
      const before = shaper.exposedParams.value.length
      shaper.addParam()
      expect(shaper.exposedParams.value).toHaveLength(before + 1)
      const added = shaper.exposedParams.value[shaper.exposedParams.value.length - 1]
      expect(added.key).toBe('')
      expect(added.type).toBe('text')
      expect(added.hidden).toBe(false)
    })
  })

  // ── selectedNodeInfo ───────────────────────────
  describe('selectedNodeInfo', () => {
    it('返回选中节点的 class_type 和 inputs', () => {
      shaper.selectedNodeId.value = '3'
      expect(shaper.selectedNodeInfo.value).not.toBeNull()
      expect(shaper.selectedNodeInfo.value!.class_type).toBe('CheckpointLoaderSimple')
      expect(shaper.selectedNodeInfo.value!.inputs).toBeDefined()
    })

    it('workflow 中无此节点时返回 null', () => {
      shaper.selectedNodeId.value = '999'
      expect(shaper.selectedNodeInfo.value).toBeNull()
    })
  })
})
