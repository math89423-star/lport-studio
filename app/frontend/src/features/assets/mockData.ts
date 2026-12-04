/**
 * Mock data for Assets Inventory
 * 用于开发和测试的模拟数据
 */

import type { DependencyGraph } from './types'

interface Asset {
  id: string; name: string; type: string; path: string; size: number; hash: string;
  metadata: Record<string, any>;
  dependencies: { usedByTemplates: string[]; requiredModels: string[] };
  probeId: string; probeName: string; stats?: Record<string, any>;
  createdAt: string; updatedAt: string;
}

interface AssetCategoryStats {
  type: string; count: number; totalSize: number; label: string; icon: string;
}

interface ProbeAssets {
  probeId: string; probeName: string; status: string;
  assets: Asset[]; stats: { totalAssets: number; totalSize: number; byType: Record<string, number> };
}

export const mockAssets: Asset[] = [
  {
    id: 'asset-001',
    name: 'realisticVisionV60_v60B1VAE.safetensors',
    type: 'checkpoint',
    path: '/models/checkpoints/realisticVisionV60_v60B1VAE.safetensors',
    size: 2132000000, // ~2GB
    hash: 'abc123def456',
    metadata: {
      description: 'Realistic Vision V6.0 - 高质量写实风格大模型',
      author: 'SG_161222',
      version: '6.0 B1',
      tags: ['realistic', 'photography', 'portrait'],
      baseModel: 'SD1.5',
      primary_trigger: '',
      alternative_triggers: [],
      trigger_mode: 'none',
    },
    dependencies: {
      usedByTemplates: ['tpl-001', 'tpl-004'],
      requiredModels: []
    },
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    createdAt: '2026-01-15T08:00:00Z',
    updatedAt: '2026-04-09T10:30:00Z'
  },
  {
    id: 'asset-002',
    name: 'add_detail.safetensors',
    type: 'lora',
    path: '/models/loras/add_detail.safetensors',
    size: 144000000, // ~144MB
    hash: 'def789ghi012',
    metadata: {
      description: '增加细节的 LoRA',
      author: 'Community',
      version: '1.0',
      tags: ['detail', 'enhancement'],
      baseModel: 'SD1.5',
      primary_trigger: 'add_detail',
      alternative_triggers: [],
      trigger_mode: 'explicit',
    },
    dependencies: {
      usedByTemplates: ['tpl-001', 'tpl-002', 'tpl-003'],
      requiredModels: []
    },
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    createdAt: '2026-02-01T10:00:00Z',
    updatedAt: '2026-04-09T14:20:00Z'
  },
  {
    id: 'asset-003',
    name: 'vae-ft-mse-840000-ema-pruned.safetensors',
    type: 'vae',
    path: '/models/vae/vae-ft-mse-840000-ema-pruned.safetensors',
    size: 334000000, // ~334MB
    hash: 'ghi345jkl678',
    metadata: {
      description: 'Stable Diffusion VAE',
      author: 'Stability AI',
      version: '1.0',
      tags: ['vae', 'standard'],
      baseModel: 'SD1.5'
    },
    dependencies: {
      usedByTemplates: ['tpl-001', 'tpl-002', 'tpl-003', 'tpl-004'],
      requiredModels: []
    },
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    stats: {
      usageCount: 892,
      lastUsed: '2026-04-09T15:00:00Z',
      downloadCount: 12340
    },
    createdAt: '2026-01-10T09:00:00Z',
    updatedAt: '2026-04-09T15:00:00Z'
  },
  {
    id: 'asset-004',
    name: 'control_v11p_sd15_openpose.pth',
    type: 'controlnet',
    path: '/models/controlnet/control_v11p_sd15_openpose.pth',
    size: 1450000000, // ~1.45GB
    hash: 'jkl901mno234',
    metadata: {
      description: 'ControlNet OpenPose 模型',
      author: 'lllyasviel',
      version: '1.1',
      tags: ['controlnet', 'pose', 'openpose'],
      baseModel: 'SD1.5'
    },
    dependencies: {
      usedByTemplates: ['tpl-001'],
      requiredModels: []
    },
    probeId: 'probe-002',
    probeName: 'GPU-02 (RTX 4080)',
    stats: {
      usageCount: 234,
      lastUsed: '2026-04-08T16:30:00Z',
      downloadCount: 3450
    },
    createdAt: '2026-02-15T11:00:00Z',
    updatedAt: '2026-04-08T16:30:00Z'
  },
  {
    id: 'asset-005',
    name: 'ESRGAN_4x.pth',
    type: 'upscaler',
    path: '/models/upscalers/ESRGAN_4x.pth',
    size: 67000000, // ~67MB
    hash: 'mno567pqr890',
    metadata: {
      description: 'ESRGAN 4倍放大模型',
      author: 'xinntao',
      version: '1.0',
      tags: ['upscaler', 'esrgan', '4x']
    },
    dependencies: {
      usedByTemplates: ['tpl-002', 'tpl-004'],
      requiredModels: []
    },
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    stats: {
      usageCount: 567,
      lastUsed: '2026-04-09T12:00:00Z',
      downloadCount: 8900
    },
    createdAt: '2026-01-20T13:00:00Z',
    updatedAt: '2026-04-09T12:00:00Z'
  },
  {
    id: 'asset-006',
    name: 'ComfyUI-Manager',
    type: 'custom_node',
    path: '/custom_nodes/ComfyUI-Manager',
    size: 5600000, // ~5.6MB
    hash: 'pqr123stu456',
    metadata: {
      description: 'ComfyUI 管理器插件',
      author: 'ltdrdata',
      version: '2.1.0',
      tags: ['manager', 'utility']
    },
    dependencies: {
      usedByTemplates: [],
      requiredModels: []
    },
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    stats: {
      usageCount: 0,
      downloadCount: 15600
    },
    createdAt: '2026-01-05T07:00:00Z',
    updatedAt: '2026-03-20T09:00:00Z'
  }
]

export const mockCategoryStats: AssetCategoryStats[] = [
  { type: 'checkpoint', count: 12, totalSize: 25600000000, label: '大模型', icon: 'Target' },
  { type: 'lora', count: 45, totalSize: 6480000000, label: 'LoRA', icon: 'Palette' },
  { type: 'vae', count: 3, totalSize: 1002000000, label: 'VAE', icon: 'Wrench' },
  { type: 'controlnet', count: 8, totalSize: 11600000000, label: 'ControlNet', icon: 'Gamepad2' },
  { type: 'upscaler', count: 5, totalSize: 335000000, label: '放大模型', icon: 'Search' },
  { type: 'embedding', count: 23, totalSize: 115000000, label: 'Embedding', icon: 'FileText' },
  { type: 'custom_node', count: 15, totalSize: 84000000, label: '自定义节点', icon: 'Plug' }
]

export const mockProbeAssets: ProbeAssets[] = [
  {
    probeId: 'probe-001',
    probeName: 'GPU-01 (RTX 4090)',
    status: 'online',
    assets: mockAssets.filter(a => a.probeId === 'probe-001'),
    stats: {
      totalAssets: 5,
      totalSize: 3131600000,
      byType: {
        checkpoint: 1,
        lora: 1,
        vae: 1,
        upscaler: 1,
        custom_node: 1,
        controlnet: 0,
        embedding: 0
      }
    }
  },
  {
    probeId: 'probe-002',
    probeName: 'GPU-02 (RTX 4080)',
    status: 'online',
    assets: mockAssets.filter(a => a.probeId === 'probe-002'),
    stats: {
      totalAssets: 1,
      totalSize: 1450000000,
      byType: {
        checkpoint: 0,
        lora: 0,
        vae: 0,
        upscaler: 0,
        custom_node: 0,
        controlnet: 1,
        embedding: 0
      }
    }
  }
]

export const mockDependencyGraph: DependencyGraph = {
  nodes: [
    { id: 'asset-001', name: 'realisticVisionV60', type: 'asset', assetType: 'checkpoint' },
    { id: 'asset-002', name: 'add_detail', type: 'asset', assetType: 'lora' },
    { id: 'asset-003', name: 'vae-ft-mse', type: 'asset', assetType: 'vae' },
    { id: 'tpl-001', name: '赛博朋克人像', type: 'template' },
    { id: 'tpl-004', name: '产品摄影大师', type: 'template' }
  ],
  edges: [
    { source: 'tpl-001', target: 'asset-001', type: 'uses' },
    { source: 'tpl-001', target: 'asset-002', type: 'uses' },
    { source: 'tpl-001', target: 'asset-003', type: 'uses' },
    { source: 'tpl-004', target: 'asset-001', type: 'uses' },
    { source: 'tpl-004', target: 'asset-003', type: 'uses' }
  ]
}

// Mock API 延迟
export const mockDelay = (ms: number = 800) =>
  new Promise(resolve => setTimeout(resolve, ms))

// 获取资产列表
export const fetchMockAssets = async (probeId?: string) => {
  await mockDelay()
  const assets = probeId
    ? mockAssets.filter(a => a.probeId === probeId)
    : mockAssets

  return {
    assets,
    categoryStats: mockCategoryStats
  }
}

// 获取探针资产
export const fetchMockProbeAssets = async () => {
  await mockDelay()
  return mockProbeAssets
}

// 获取依赖关系图
export const fetchMockDependencyGraph = async (assetId: string) => {
  await mockDelay()
  return mockDependencyGraph
}

// 获取模板依赖
export const fetchMockTemplateDependencies = async (templateId: string) => {
  await mockDelay()
  return mockDependencyGraph
}
