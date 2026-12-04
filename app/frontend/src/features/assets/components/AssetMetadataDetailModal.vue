<!-- features/assets/components/AssetMetadataDetailModal.vue -->
<template>
  <Teleport to="body">
    <div
      v-if="isOpen"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-xs"
    >
      <div class="bg-gray-900 border border-cyan-500/30 rounded-lg shadow-2xl w-full max-w-6xl max-h-[95vh] overflow-hidden flex flex-col">
        <!-- 头部 -->
        <div class="flex items-center justify-between p-6 border-b border-cyan-500/30">
          <div>
            <h2 class="text-2xl font-bold text-white flex items-center gap-2">
              <component :is="FileText" :size="24" class="text-cyan-400" />
              <span>资产详情</span>
            </h2>
            <p class="text-sm text-gray-400 mt-1">{{ model?.name || '未知资产' }}</p>
          </div>
          <button
            @click="handleClose"
            class="text-gray-400 hover:text-white transition-colors"
          >
            <component :is="X" :size="24" />
          </button>
        </div>

        <!-- 内容区（可滚动） -->
        <div class="flex-1 overflow-y-auto p-6 space-y-6">
          <!-- 基础信息 -->
          <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="FileText" :size="18" />
              基础信息
            </h3>
            <div class="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span class="text-gray-400">资产类型：</span>
                <span class="text-white">{{ getAssetTypeLabelCN(model?.type) }}</span>
              </div>
              <div>
                <span class="text-gray-400">文件名：</span>
                <span class="text-white break-all">{{ model?.name }}</span>
              </div>
              <div class="col-span-2">
                <span class="text-gray-400">路径：</span>
                <span class="text-white text-xs break-all">{{ model?.path }}</span>
              </div>
            </div>
          </section>

          <!-- 封面缩略图（Checkpoint / Diffusion Model / LoRA） -->
          <section v-if="['checkpoint', 'diffusion_model', 'lora'].includes(model?.type)" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Image" :size="18" />
              封面缩略图
            </h3>
            <div class="mx-auto max-w-xs">
              <div class="w-full aspect-square rounded-lg overflow-hidden bg-gray-700 flex items-center justify-center">
                <img
                  v-if="detailThumbSrc && !detailThumbError"
                  :src="detailThumbSrc"
                  class="w-full h-full object-cover"
                  @error="detailThumbError = true"
                />
                <component v-else :is="Image" :size="64" class="text-gray-500" />
              </div>
              <button
                v-if="detailThumbSrc && !detailThumbError"
                @click="showDetailLightbox = true"
                class="mt-3 w-full px-4 py-2 bg-gray-700 hover:bg-gray-600 text-cyan-400 text-sm font-bold rounded-lg transition-colors flex items-center justify-center gap-2"
              >
                <component :is="ZoomIn" :size="16" />
                查看大图
              </button>
            </div>
          </section>

          <!-- 封面 Lightbox -->
          <Teleport to="body">
            <div
              v-if="showDetailLightbox"
              class="fixed inset-0 z-[110] flex items-center justify-center bg-black/90 backdrop-blur-xs"
              @click="showDetailLightbox = false"
            >
              <button
                @click="showDetailLightbox = false"
                class="absolute top-4 right-4 p-2 text-white/70 hover:text-white transition-colors z-10"
              >
                <component :is="X" :size="32" />
              </button>
              <img
                :src="detailThumbSrc!"
                class="max-w-[90vw] max-h-[90vh] object-contain rounded-lg shadow-2xl"
                @click.stop
              />
            </div>
          </Teleport>

          <!-- 元数据状态 -->
          <div v-if="!hasMetadata" class="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4">
            <div class="flex items-start gap-3">
              <component :is="AlertTriangle" :size="24" class="text-yellow-400 shrink-0 mt-0.5" />
              <div class="flex-1">
                <h4 class="text-yellow-400 font-bold mb-1">该资产尚未填写元数据</h4>
                <p class="text-gray-300 text-sm mb-3">
                  填写元数据后，AI 副驾才能做专业的资产感知路由和推荐。
                </p>
                <button
                  @click="handleEdit"
                  class="px-4 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-lg transition-colors flex items-center gap-1.5"
                >
                  <component :is="Edit" :size="14" />
                  立即填写元数据
                </button>
              </div>
            </div>
          </div>

          <!-- 架构信息 -->
          <section v-if="hasMetadata" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Box" :size="18" />
              架构信息
            </h3>
            <div class="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span class="text-gray-400">架构家族：</span>
                <span class="text-white">{{ getModelFamilyLabel(metadata?.architecture_family || model?.architecture_family) || '未设置' }}</span>
              </div>
            </div>
          </section>

          <!-- 语义信息（仅 LoRA） -->
          <section v-if="hasMetadata && model?.type === 'lora' && metadata?.semantic_role" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Target" :size="18" />
              语义信息
            </h3>
            <div class="space-y-3 text-sm">
              <div>
                <span class="text-gray-400">语义角色：</span>
                <span class="text-white">{{ getRoleLabel(metadata?.semantic_role) }}</span>
              </div>
            </div>
          </section>

          <!-- 触发词与概念词（仅 LoRA） -->
          <section v-if="hasMetadata && model?.type === 'lora'" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Key" :size="18" />
              触发词与概念词
            </h3>
            <div class="space-y-3 text-sm">
              <div>
                <span class="text-gray-400">触发模式：</span>
                <span class="text-white">{{ getTriggerModeLabel(metadata?.trigger_mode) }}</span>
              </div>
              <div v-if="metadata?.trigger_mode === 'explicit'">
                <span class="text-gray-400">主触发词：</span>
                <span class="text-white font-mono bg-gray-700 px-2 py-1 rounded">
                  {{ metadata?.primary_trigger || '未设置' }}
                </span>
              </div>
              <div v-if="metadata?.alternative_triggers && metadata.alternative_triggers.length > 0">
                <span class="text-gray-400">备选触发词：</span>
                <div class="flex flex-wrap gap-2 mt-2">
                  <span
                    v-for="(t, i) in metadata.alternative_triggers"
                    :key="i"
                    class="text-white font-mono bg-gray-700 px-2 py-1 rounded text-xs"
                  >{{ t }}</span>
                </div>
              </div>
              <div v-if="metadata?.concept_tags && metadata.concept_tags.length > 0">
                <span class="text-gray-400">概念词：</span>
                <div class="flex flex-wrap gap-2 mt-2">
                  <span
                    v-for="(t, i) in metadata.concept_tags"
                    :key="i"
                    class="text-emerald-300 font-mono bg-emerald-500/10 border border-emerald-500/20 px-2 py-1 rounded text-xs"
                  >{{ t }}</span>
                </div>
              </div>
              <div>
                <span class="text-gray-400">注入位置：</span>
                <span class="text-white">{{ getPlacementLabel(metadata?.trigger_placement) }}</span>
              </div>
              <div v-if="metadata?.strength_default != null">
                <span class="text-gray-400">推荐强度：</span>
                <span class="text-white">{{ metadata.strength_default }}</span>
                <span v-if="metadata?.strength_range_max != null" class="text-gray-400">
                  （上限 {{ metadata.strength_range_max }}）
                </span>
              </div>
            </div>
          </section>

          <!-- Checkpoint / Diffusion Model 推荐参数 -->
          <section v-if="hasMetadata && (model?.type === 'checkpoint' || model?.type === 'diffusion_model')" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Sliders" :size="18" />
              推荐参数
            </h3>
            <div class="grid grid-cols-2 gap-4 text-sm">
              <div>
                <span class="text-gray-400">Sampler：</span>
                <span class="text-white">{{ metadata?.recommended_sampler || '未设置' }}</span>
              </div>
              <div>
                <span class="text-gray-400">Scheduler：</span>
                <span class="text-white">{{ metadata?.recommended_scheduler || '未设置' }}</span>
              </div>
              <div>
                <span class="text-gray-400">Steps：</span>
                <span class="text-white">{{ metadata?.recommended_steps || '未设置' }}</span>
              </div>
              <div>
                <span class="text-gray-400">CFG：</span>
                <span class="text-white">{{ metadata?.recommended_cfg || '未设置' }}</span>
              </div>
            </div>
          </section>

          <!-- 用户备注 -->
          <section v-if="hasMetadata && metadata?.user_notes" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="FileText" :size="18" />
              用户备注
            </h3>
            <p class="text-gray-300 text-sm whitespace-pre-wrap">{{ metadata.user_notes }}</p>
          </section>
        </div>

        <!-- 底部操作栏 -->
        <div class="flex items-center justify-between p-6 border-t border-cyan-500/30 bg-gray-800/50">
          <div class="text-sm text-gray-400">
            {{ hasMetadata ? '查看模式（只读）' : '该资产尚未填写元数据' }}
          </div>
          <div class="flex gap-3">
            <button
              @click="handleClose"
              class="px-6 py-2 bg-gray-700 hover:bg-gray-600 text-white font-bold rounded-lg transition-colors"
            >
              关闭
            </button>
            <button
              v-if="hasMetadata"
              @click="handleEdit"
              class="px-6 py-2 bg-cyan-500 hover:bg-cyan-400 text-black font-bold rounded-lg transition-colors flex items-center gap-1.5"
            >
              <component :is="Edit" :size="14" />
              编辑元数据
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { FileText, X, AlertTriangle, Edit, Box, Target, Key, Sliders, Image, ZoomIn } from '@/components/icons'
import { getAssetTypeLabelCN, getModelFamilyLabel } from '../constants'

const props = defineProps<{
  isOpen: boolean
  model: any
}>()

const emit = defineEmits<{
  'close': []
  'edit': [model: any]
}>()

const metadata = computed(() => props.model?.metadata)
const hasMetadata = computed(() => !!metadata.value)

// ── 封面缩略图（只读预览） ──
const detailThumbError = ref(false)
const showDetailLightbox = ref(false)

const detailThumbSrc = computed(() => {
  if (!props.model?.name) return null
  const thumbPath = props.model?.metadata?.thumbnail_path
  return thumbPath
    ? `/api/assets/metadata/thumbnails/${encodeURIComponent(thumbPath)}`
    : `/api/assets/metadata/thumbnails/${encodeURIComponent(props.model.name)}`
})

watch(() => props.model, () => {
  detailThumbError.value = false
  showDetailLightbox.value = false
})

const handleClose = () => {
  emit('close')
}

const handleEdit = () => {
  emit('edit', props.model)
}

const getRoleLabel = (role: string): string => {
  const labels: Record<string, string> = {
    character: 'Character - 角色', style: 'Style - 风格',
    outfit: 'Outfit - 服装', pose: 'Pose - 姿势',
    expression: 'Expression - 表情', hair: 'Hair - 发型',
    body: 'Body - 体型', concept: 'Concept - 概念',
    object: 'Object - 物体', background: 'Background - 场景',
    lighting: 'Lighting - 光影', detail: 'Detail - 细节增强',
    quality: 'Quality - 画质', effect: 'Effect - 特效',
    fix: 'Fix - 修复',
  }
  return labels[role] || role || '未设置'
}

const getTriggerModeLabel = (mode: string): string => {
  const labels: Record<string, string> = {
    explicit: '有明确触发词', none: '无触发词', concept_only: '仅靠概念词激活',
  }
  return labels[mode] || mode || '未知'
}

const getPlacementLabel = (placement: string): string => {
  const labels: Record<string, string> = {
    both: 'text_g + text_l', text_g: '仅 text_g', text_l: '仅 text_l',
  }
  return labels[placement] || placement || 'both'
}
</script>

<style scoped>
/* ── 双主题语义 Token 覆盖 Tailwind 硬编码色 ── */

/* Modal overlay */
.bg-black\/80 { background-color: rgba(0, 0, 0, 0.8); }

/* Surface */
.bg-gray-900 { background-color: var(--color-surface-card); }
.bg-gray-800\/50 { background-color: var(--color-surface-card-alt); }
.bg-gray-700 { background-color: var(--color-surface-input); }
.hover\:bg-gray-600:hover { background-color: var(--color-surface-card-hover); }

/* Border */
.border-cyan-500\/30,
.border-cyan-500\/20 { border-color: var(--color-border-card); }

/* Text */
.text-white { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.text-gray-300 { color: var(--color-text-body); }
.text-cyan-400 { color: var(--color-text-link); }
.text-emerald-300 { color: var(--color-status-success); }
.text-yellow-400 { color: var(--color-status-warning); }

/* Brand buttons */
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.hover\:bg-cyan-400:hover { background-color: var(--color-brand-primary-hover); }
.text-black { color: var(--color-text-on-brand); }

/* Warning banner */
.bg-yellow-500\/10 { background-color: var(--color-status-warning-soft); }
.border-yellow-500\/30 { border-color: var(--color-status-warning-border); }

/* Concept tags */
.bg-emerald-500\/10 { background-color: var(--color-status-success-soft); }
.border-emerald-500\/20 { border-color: var(--color-status-success-border); }

/* Bottom bar */
.border-t { border-color: var(--color-border-card); }
</style>
