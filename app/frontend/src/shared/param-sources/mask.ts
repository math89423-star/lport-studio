import { registerParamSource } from './registry'
import UploadMaskProvider from './providers/UploadMaskProvider.vue'
import DrawMaskProvider from './providers/DrawMaskProvider.vue'
import AIGenerateMaskProvider from './providers/AIGenerateMaskProvider.vue'

registerParamSource('mask', {
  id: 'upload',
  label: '上传文件',
  icon: 'Upload',
  component: UploadMaskProvider,
  isAvailable: () => ({ ok: true }),
})

registerParamSource('mask', {
  id: 'draw',
  label: '手绘',
  icon: 'Pencil',
  component: DrawMaskProvider,
  isAvailable: () => {
    // 允许无原图盲绘（画布默认 512x512）
    return { ok: true }
  },
})

registerParamSource('mask', {
  id: 'ai_generate',
  label: 'AI 生成',
  icon: 'Sparkles',
  component: AIGenerateMaskProvider,
  isAvailable: (ctx) => {
    if (!ctx.sourceImage) return { ok: false, reason: '需要原图才能AI生成遮罩' }
    return { ok: true }
  },
})
