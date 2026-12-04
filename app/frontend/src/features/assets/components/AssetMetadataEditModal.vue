<!-- features/assets/components/AssetMetadataEditModal.vue -->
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
              <component :is="Edit" :size="24" class="text-cyan-400" />
              <span>编辑资产元数据</span>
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
            <div class="grid grid-cols-2 gap-4">
              <div>
                <label class="block text-sm font-bold text-gray-300 mb-2">资产类型</label>
                <input
                  v-model="assetType"
                  type="text"
                  disabled
                  class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-gray-400"
                />
              </div>
              <div>
                <label class="block text-sm font-bold text-gray-300 mb-2 flex items-center justify-between">
                  <span>文件名</span>
                  <button
                    v-if="!hasMetadata"
                    @click="autoInfer"
                    :disabled="inferring"
                    class="text-xs px-3 py-1 rounded border border-cyan-500/50 text-cyan-400 hover:bg-cyan-500/20 transition-colors disabled:opacity-50"
                    title="从文件名自动推断架构族系、语义角色等"
                  >
                    {{ inferring ? '推断中…' : '自动补全' }}
                  </button>
                </label>
                <input
                  v-model="filename"
                  type="text"
                  disabled
                  class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-gray-400"
                />
              </div>
              <div class="col-span-2">
                <label class="block text-sm font-bold text-gray-300 mb-2">展示名称</label>
                <input
                  v-model="form.display_name"
                  type="text"
                  placeholder="给这个资产起个好记的名字..."
                  class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
                />
              </div>
            </div>
          </section>

          <!-- 封面缩略图（Checkpoint / Diffusion Model / LoRA） -->
          <section v-if="['checkpoint', 'diffusion_model', 'lora'].includes(assetType)" class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Image" :size="18" />
              封面缩略图
            </h3>
            <!-- 封面大图 -->
            <div
              class="relative mx-auto max-w-xs"
              @mouseenter="thumbHovering = true"
              @mouseleave="thumbHovering = false"
            >
              <div class="w-full aspect-square rounded-lg overflow-hidden bg-gray-700 flex items-center justify-center">
                <img
                  v-if="editThumbnailSrc && !thumbError"
                  :src="editThumbnailSrc"
                  class="w-full h-full object-cover"
                  @error="thumbError = true"
                />
                <component v-else :is="Image" :size="64" class="text-gray-500" />
              </div>
              <!-- 悬浮替换按钮 -->
              <div
                :class="[
                  'absolute inset-0 flex items-end justify-center pb-3 transition-opacity rounded-lg bg-black/40',
                  thumbHovering ? 'opacity-100' : 'opacity-0'
                ]"
              >
                <input
                  ref="thumbFileInput"
                  type="file"
                  accept="image/*"
                  class="hidden"
                  @change="handleThumbSelect"
                />
                <button
                  @click="thumbFileInput?.click()"
                  :disabled="thumbUploading"
                  class="px-4 py-2 bg-cyan-500/90 hover:bg-cyan-400 text-black text-sm font-bold rounded-lg transition-colors flex items-center gap-2 disabled:opacity-50 shadow-lg"
                >
                  <component :is="Upload" :size="14" />
                  {{ thumbUploading ? '上传中...' : (editThumbnailSrc && !thumbError ? '替换封面' : '上传封面') }}
                </button>
              </div>
            </div>
            <p class="text-xs text-gray-500 mt-3 text-center">支持 PNG / JPG / WebP，鼠标悬停封面可替换</p>
          </section>

          <!-- 架构信息 -->
          <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="Box" :size="18" />
              架构信息
            </h3>
            <div>
              <label class="block text-sm font-bold text-gray-300 mb-2">架构家族</label>
              <GroupedSelect
                v-model="archFamilySelect"
                :groups="archFamilyGroups"
                placeholder="未设置"
              />
              <input
                v-if="archFamilySelect === '__custom__'"
                v-model="customArchInput"
                type="text"
                placeholder="输入自定义架构族系名…"
                class="w-full mt-2 px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 transition-colors"
              />
              <p class="text-xs text-gray-500 mt-1">非标准值可选"自定义…"输入，后端会自动归一化为标准族系名或 Other。具体模型名/微调分支请填入下方"基础模型"字段。</p>
              <div class="mt-4">
                <label class="block text-sm font-bold text-gray-300 mb-2">兼容架构（可多选）</label>
                <div class="flex flex-wrap gap-2">
                  <label
                    v-for="f in COMPATIBLE_FAMILY_OPTIONS"
                    :key="f"
                    class="inline-flex items-center gap-1.5 px-2.5 py-1.5 bg-gray-700/50 border border-gray-600 rounded text-xs text-gray-300 cursor-pointer hover:border-cyan-500/30 transition-colors"
                    :class="{ 'bg-cyan-500/20 border-cyan-500/50 text-cyan-300': form.compatible_with.includes(f) }"
                  >
                    <input
                      type="checkbox"
                      :value="f"
                      v-model="form.compatible_with"
                      class="sr-only"
                    />
                    {{ getModelFamilyLabel(f) }}
                  </label>
                </div>
              </div>
            </div>
          </section>

          <!-- ============ LoRA 专属 ============ -->
          <template v-if="assetType === 'lora'">
            <!-- 语义信息 -->
            <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
                <component :is="Target" :size="18" />
                语义信息
              </h3>
              <div class="space-y-4">
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">语义角色</label>
                  <select
                    v-model="form.semantic_role"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-hidden focus:border-cyan-500"
                  >
                    <option :value="null">请选择</option>
                    <option value="character">Character - 角色</option>
                    <option value="style">Style - 风格</option>
                    <option value="outfit">Outfit - 服装</option>
                    <option value="pose">Pose - 姿势</option>
                    <option value="expression">Expression - 表情</option>
                    <option value="hair">Hair - 发型</option>
                    <option value="body">Body - 体型</option>
                    <option value="concept">Concept - 概念</option>
                    <option value="object">Object - 物体</option>
                    <option value="background">Background - 场景</option>
                    <option value="lighting">Lighting - 光影</option>
                    <option value="detail">Detail - 细节增强</option>
                    <option value="quality">Quality - 画质</option>
                    <option value="effect">Effect - 特效</option>
                    <option value="fix">Fix - 修复</option>
                  </select>
                </div>
              </div>
            </section>

            <!-- 触发词 -->
            <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
                <component :is="Key" :size="18" />
                触发词与概念词
              </h3>
              <div class="space-y-4">
                <!-- 触发模式 -->
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">触发模式</label>
                  <select
                    v-model="form.trigger_mode"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-hidden focus:border-cyan-500"
                  >
                    <option value="none">无触发词</option>
                    <option value="explicit">有明确触发词</option>
                    <option value="concept_only">仅靠概念词激活</option>
                  </select>
                  <p class="text-xs text-gray-500 mt-1">
                    explicit = 模型训练时绑定了特定 token；concept_only = 靠概念词/描述激活；none = 无需触发
                  </p>
                </div>

                <!-- 主触发词（仅 explicit 模式） -->
                <div v-if="form.trigger_mode === 'explicit'">
                  <label class="block text-sm font-bold text-gray-300 mb-2">主触发词 *</label>
                  <input
                    v-model="form.primary_trigger"
                    type="text"
                    placeholder="例如: raiden_shogun"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>

                <!-- 备选触发词 -->
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">备选触发词（逗号分隔）</label>
                  <input
                    v-model="alternativeTriggersText"
                    type="text"
                    placeholder="例如: raiden, shogun"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>

                <!-- 概念词 -->
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">概念词 / Recommended Tags（逗号分隔）</label>
                  <input
                    v-model="conceptTagsText"
                    type="text"
                    placeholder="例如: 女性, 和服, 雷电, 东方"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                  <p class="text-xs text-gray-500 mt-1">描述 LoRA 主题概念的普通 tag，可被改写/翻译。无触发词时靠它激活。</p>
                </div>

                <!-- 触发词放置 -->
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">触发词注入位置</label>
                  <select
                    v-model="form.trigger_placement"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-hidden focus:border-cyan-500"
                  >
                    <option value="both">text_g + text_l（两端）</option>
                    <option value="text_g">仅 text_g</option>
                    <option value="text_l">仅 text_l</option>
                  </select>
                </div>
              </div>
            </section>

            <!-- 强度 -->
            <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
                <component :is="Sliders" :size="18" />
                推荐强度
              </h3>
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">默认强度</label>
                  <input
                    v-model.number="form.strength_default"
                    type="number"
                    step="0.05"
                    min="0"
                    max="2"
                    placeholder="例如: 0.8"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">强度上限</label>
                  <input
                    v-model.number="form.strength_range_max"
                    type="number"
                    step="0.05"
                    min="0"
                    max="2"
                    placeholder="例如: 1.2"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>
              </div>
            </section>
          </template>

          <!-- ============ Checkpoint / Diffusion Model 专属 ============ -->
          <template v-if="assetType === 'checkpoint' || assetType === 'diffusion_model'">
            <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
                <component :is="Box" :size="18" />
                基础模型信息
              </h3>
              <div>
                <label class="block text-sm font-bold text-gray-300 mb-2">基础模型（Base Model）</label>
                <input
                  v-model="form.base_model"
                  type="text"
                  placeholder="例如: NoobAI, Animagine, WAI, Hassaku, SDXL Lightning..."
                  class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                />
                <p class="text-xs text-gray-500 mt-1">具体的模型名或微调分支名。架构家族请在上方"架构信息"中选择。</p>
              </div>
            </section>

            <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
              <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
                <component :is="Sliders" :size="18" />
                推荐参数（可选）
              </h3>
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">推荐 Sampler</label>
                  <select
                    v-model="form.recommended_sampler"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-hidden focus:border-cyan-500"
                  >
                    <option value="">未设置</option>
                    <!-- Euler 族 -->
                    <option value="euler">Euler</option>
                    <option value="euler_cfg_pp">Euler CFG++</option>
                    <option value="euler_ancestral">Euler Ancestral</option>
                    <option value="euler_ancestral_cfg_pp">Euler Ancestral CFG++</option>
                    <!-- Heun 族 -->
                    <option value="heun">Heun</option>
                    <option value="heunpp2">Heun++ 2</option>
                    <option value="exp_heun_2_x0">Exp Heun 2 x0</option>
                    <option value="exp_heun_2_x0_sde">Exp Heun 2 x0 SDE</option>
                    <!-- DPM 2 族 -->
                    <option value="dpm_2">DPM 2</option>
                    <option value="dpm_2_ancestral">DPM 2 Ancestral</option>
                    <!-- DPM++ 2S 族 -->
                    <option value="dpmpp_2s_ancestral">DPM++ 2S Ancestral</option>
                    <option value="dpmpp_2s_ancestral_cfg_pp">DPM++ 2S Ancestral CFG++</option>
                    <!-- DPM++ SDE 族 -->
                    <option value="dpmpp_sde">DPM++ SDE</option>
                    <option value="dpmpp_sde_gpu">DPM++ SDE GPU</option>
                    <!-- DPM++ 2M 族 -->
                    <option value="dpmpp_2m">DPM++ 2M</option>
                    <option value="dpmpp_2m_cfg_pp">DPM++ 2M CFG++</option>
                    <option value="dpmpp_2m_sde">DPM++ 2M SDE</option>
                    <option value="dpmpp_2m_sde_gpu">DPM++ 2M SDE GPU</option>
                    <option value="dpmpp_2m_sde_heun">DPM++ 2M SDE Heun</option>
                    <option value="dpmpp_2m_sde_heun_gpu">DPM++ 2M SDE Heun GPU</option>
                    <!-- DPM++ 3M 族 -->
                    <option value="dpmpp_3m_sde">DPM++ 3M SDE</option>
                    <option value="dpmpp_3m_sde_gpu">DPM++ 3M SDE GPU</option>
                    <!-- LMS 族 -->
                    <option value="lms">LMS</option>
                    <!-- DPM Fast / Adaptive -->
                    <option value="dpm_fast">DPM Fast</option>
                    <option value="dpm_adaptive">DPM Adaptive</option>
                    <!-- DD 族 -->
                    <option value="ddim">DDIM</option>
                    <option value="ddpm">DDPM</option>
                    <!-- UniPC 族 -->
                    <option value="uni_pc">UniPC</option>
                    <option value="uni_pc_bh2">UniPC BH2</option>
                    <!-- LCM -->
                    <option value="lcm">LCM</option>
                    <!-- IPNDM 族 -->
                    <option value="ipndm">IPNDM</option>
                    <option value="ipndm_v">IPNDM V</option>
                    <!-- DEIS -->
                    <option value="deis">DEIS</option>
                    <!-- RES 族 -->
                    <option value="res_multistep">RES Multistep</option>
                    <option value="res_multistep_cfg_pp">RES Multistep CFG++</option>
                    <option value="res_multistep_ancestral">RES Multistep Ancestral</option>
                    <option value="res_multistep_ancestral_cfg_pp">RES Multistep Ancestral CFG++</option>
                    <!-- Gradient Estimation 族 -->
                    <option value="gradient_estimation">Gradient Estimation</option>
                    <option value="gradient_estimation_cfg_pp">Gradient Estimation CFG++</option>
                    <!-- 其他 -->
                    <option value="er_sde">ER SDE</option>
                    <option value="seeds_2">Seeds 2</option>
                    <option value="seeds_3">Seeds 3</option>
                    <option value="sa_solver">SA Solver</option>
                    <option value="sa_solver_pece">SA Solver PECE</option>
                  </select>
                </div>
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">推荐 Scheduler</label>
                  <select
                    v-model="form.recommended_scheduler"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white focus:outline-hidden focus:border-cyan-500"
                  >
                    <option value="">未设置</option>
                    <option value="simple">Simple</option>
                    <option value="normal">Normal</option>
                    <option value="karras">Karras</option>
                    <option value="exponential">Exponential</option>
                    <option value="sgm_uniform">SGM Uniform</option>
                    <option value="ddim_uniform">DDIM Uniform</option>
                    <option value="beta">Beta</option>
                    <option value="linear_quadratic">Linear Quadratic</option>
                    <option value="kl_optimal">KL Optimal</option>
                  </select>
                </div>
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">推荐 Steps</label>
                  <input
                    v-model.number="form.recommended_steps"
                    type="number"
                    min="1"
                    max="200"
                    placeholder="例如: 30"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label class="block text-sm font-bold text-gray-300 mb-2">推荐 CFG</label>
                  <input
                    v-model.number="form.recommended_cfg"
                    type="number"
                    step="0.5"
                    min="1"
                    max="30"
                    placeholder="例如: 7.0"
                    class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500"
                  />
                </div>
              </div>
            </section>
          </template>

          <!-- 用户备注（所有类型通用） -->
          <section class="bg-gray-800/50 border border-cyan-500/20 rounded-lg p-4">
            <h3 class="text-lg font-bold text-cyan-400 mb-4 flex items-center gap-2">
              <component :is="FileText" :size="18" />
              用户备注
            </h3>
            <textarea
              v-model="form.user_notes"
              rows="8"
              placeholder="记录使用心得、推荐参数、注意事项等..."
              class="w-full px-4 py-2 bg-gray-700 border border-gray-600 rounded-lg text-white placeholder-gray-500 focus:outline-hidden focus:border-cyan-500 resize-y min-h-[120px]"
            ></textarea>
          </section>

        </div>

        <!-- 底部操作栏 -->
        <div class="flex items-center justify-between p-6 border-t border-cyan-500/30 bg-gray-800/50">
          <div class="text-sm text-gray-400">
            Copilot 做资产感知路由的关键数据源
          </div>
          <div class="flex gap-3">
            <button
              @click="handleClose"
              class="px-6 py-2 bg-gray-700 hover:bg-gray-600 text-white font-bold rounded-lg transition-colors"
            >
              取消
            </button>
            <button
              @click="handleSave"
              :disabled="saving"
              class="px-6 py-2 bg-cyan-500 hover:bg-cyan-400 disabled:bg-gray-700 disabled:text-gray-500 text-black font-bold rounded-lg transition-colors"
            >
              {{ saving ? '保存中...' : '保存' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, watch, computed, onMounted } from 'vue'
import axios from 'axios'
import { useNotify } from '@/composables/useNotify'
import GroupedSelect from '@/shared/components/GroupedSelect.vue'
import { Edit, X, FileText, Box, Target, Key, Sliders, Image, Upload } from '@/components/icons'
import {
  MODEL_FAMILY_GROUPS,
  ALL_STANDARD_FAMILIES,
  getModelFamilyLabel,
  getCompatibleFamilies,
} from '../constants/modelFamilies'

const notify = useNotify()

const props = defineProps<{
  isOpen: boolean
  model: any
}>()

const emit = defineEmits<{
  'close': []
  'saved': []
}>()

const saving = ref(false)

// ── 封面缩略图 ──
const thumbFileInput = ref<HTMLInputElement | null>(null)
const thumbError = ref(false)
const thumbUploading = ref(false)
const thumbVersion = ref(0)
const thumbHovering = ref(false)

const editThumbnailSrc = computed(() => {
  if (!filename.value) return null
  const thumbPath = props.model?.metadata?.thumbnail_path
  const base = thumbPath
    ? `/api/assets/metadata/thumbnails/${encodeURIComponent(thumbPath)}`
    : `/api/assets/metadata/thumbnails/${encodeURIComponent(filename.value)}`
  const v = thumbVersion.value ? `?v=${thumbVersion.value}` : ''
  return base + v
})

const handleThumbSelect = async (e: Event) => {
  const target = e.target as HTMLInputElement
  const file = target.files?.[0]
  if (!file) return

  const formData = new FormData()
  formData.append('file', file)

  try {
    thumbUploading.value = true
    const res = await axios.post(
      `/api/assets/metadata/${encodeURIComponent(filename.value)}/thumbnail`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    )
    if (res.data.message === 'success') {
      thumbError.value = false
      thumbVersion.value = Date.now()
      notify.success('封面已更新')
    } else {
      notify.error('封面上传失败')
    }
  } catch {
    notify.error('封面上传失败')
  } finally {
    thumbUploading.value = false
    target.value = ''
  }
}

const assetType = ref('')
const filename = ref('')
const inferring = ref(false)
const hasMetadata = computed(() => !!props.model?.metadata)

async function autoInfer() {
  if (!filename.value || inferring.value) return
  inferring.value = true
  try {
    const res = await fetch('/api/assets/metadata/infer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename: filename.value }),
    })
    const result = await res.json()
    const inferred = result.data
    if (!inferred) return

    // 仅回填未设置字段 (不覆盖已手动填写的值)
    if (inferred.architecture_family && !form.value.architecture_family) {
      form.value.architecture_family = inferred.architecture_family
    }
    if (inferred.semantic_role && !form.value.semantic_role) {
      form.value.semantic_role = inferred.semantic_role
    }
    if (inferred.display_name && !form.value.display_name) {
      form.value.display_name = inferred.display_name
    }
    if (inferred.asset_type && !assetType.value) {
      assetType.value = inferred.asset_type
    }
    notify.success(`已推断: ${inferred.architecture_family || '?'} / ${inferred.semantic_role || '?'} / ${inferred.asset_type || '?'}`)
  } catch (e) {
    notify.error('自动推断失败')
  } finally {
    inferring.value = false
  }
}

// 预定义架构家族（从统一常量获取）
const PREDEFINED_FAMILIES = new Set(ALL_STANDARD_FAMILIES)

/** 兼容架构可选项：按当前选中的 architecture_family 动态筛选 */
const COMPATIBLE_FAMILY_OPTIONS = computed(() =>
  getCompatibleFamilies(form.value.architecture_family)
)

// v1.1 flat form data
const form = ref<Record<string, any>>({
  display_name: '',
  architecture_family: '',
  compatible_with: [],
  user_notes: '',
  // lora
  semantic_role: null,
  trigger_mode: 'none',
  primary_trigger: '',
  alternative_triggers: [] as string[],
  concept_tags: [] as string[],
  trigger_placement: 'both',
  strength_default: null,
  strength_range_max: null,
  // checkpoint
  base_model: '',
  recommended_sampler: '',
  recommended_scheduler: '',
  recommended_steps: null,
  recommended_cfg: null,
})

const alternativeTriggersText = ref('')
const conceptTagsText = ref('')

// 架构家族：全体 - 预定义 = 用户已使用的自定义族系名，出现在下拉框底部
const allFamilies = ref<string[]>([])

const customFamilies = computed(() =>
  allFamilies.value.filter(f => !PREDEFINED_FAMILIES.has(f))
)

/** 架构家族 GroupedSelect 下拉数据 */
const archFamilyGroups = computed(() => {
  const groups: Array<{ label?: string; options: Array<{ value: string; label: string }> }> = []

  // 未设置 放在最前面
  groups.push({ label: '', options: [{ value: '', label: '未设置' }] })

  for (const grp of MODEL_FAMILY_GROUPS) {
    groups.push({
      label: grp.group,
      options: grp.families.map(f => ({ value: f, label: getModelFamilyLabel(f) })),
    })
  }

  if (customFamilies.value.length > 0) {
    groups.push({
      label: '已使用过的自定义值',
      options: customFamilies.value.map(f => ({ value: f, label: f })),
    })
  }

  groups.push({ label: '其他', options: [{ value: '__custom__', label: '自定义…' }] })

  return groups
})

// 下拉框与自定义输入的双向同步
const archFamilySelect = ref('')
const customArchInput = ref('')

const allKnownFamilies = computed(() => new Set([...PREDEFINED_FAMILIES, ...allFamilies.value]))

function syncSelectFromForm() {
  const v = form.value.architecture_family
  if (!v) {
    archFamilySelect.value = ''
    customArchInput.value = ''
  } else if (allKnownFamilies.value.has(v)) {
    archFamilySelect.value = v
    customArchInput.value = ''
  } else {
    archFamilySelect.value = '__custom__'
    customArchInput.value = v
  }
}

watch(archFamilySelect, (val) => {
  if (val === '__custom__') {
    form.value.architecture_family = customArchInput.value || ''
  } else {
    form.value.architecture_family = val
    customArchInput.value = ''
  }
})

watch(customArchInput, (val) => {
  if (archFamilySelect.value === '__custom__') {
    form.value.architecture_family = val
  }
})

const fetchFamilies = async () => {
  try {
    const res = await axios.get('/api/assets/metadata/families')
    if (res.data.success) allFamilies.value = res.data.data || []
  } catch { /* best-effort */ }
}

onMounted(() => { fetchFamilies() })

watch(() => props.isOpen, (open) => {
  if (open) fetchFamilies()
})

// 初始化表单
watch(() => props.model, (newModel) => {
  if (!newModel) return
  assetType.value = newModel.type || 'lora'
  filename.value = newModel.name || ''
  thumbError.value = false
  thumbVersion.value = 0

  const meta = newModel.metadata || {}
  form.value.display_name = meta.display_name || ''
  form.value.architecture_family = meta.architecture_family || newModel.architecture_family || ''
  form.value.compatible_with = meta.compatible_with || []
  form.value.user_notes = meta.user_notes || ''

  if (assetType.value === 'lora') {
    form.value.semantic_role = meta.semantic_role || null
    form.value.trigger_mode = meta.trigger_mode || 'none'
    form.value.primary_trigger = meta.primary_trigger || ''
    form.value.alternative_triggers = meta.alternative_triggers || []
    form.value.concept_tags = meta.concept_tags || []
    form.value.trigger_placement = meta.trigger_placement || 'both'
    form.value.strength_default = meta.strength_default ?? null
    form.value.strength_range_max = meta.strength_range_max ?? null
    alternativeTriggersText.value = (meta.alternative_triggers || []).join(', ')
    conceptTagsText.value = (meta.concept_tags || []).join(', ')
  }

  if (assetType.value === 'checkpoint' || assetType.value === 'diffusion_model') {
    form.value.base_model = meta.base_model || ''
    form.value.recommended_sampler = meta.recommended_sampler || ''
    form.value.recommended_scheduler = meta.recommended_scheduler || ''
    form.value.recommended_steps = meta.recommended_steps ?? null
    form.value.recommended_cfg = meta.recommended_cfg ?? null
  }

  syncSelectFromForm()
}, { immediate: true })

// 文本 ↔ 数组同步
watch(alternativeTriggersText, (t) => {
  form.value.alternative_triggers = t ? t.split(',').map(s => s.trim()).filter(Boolean) : []
})
watch(conceptTagsText, (t) => {
  form.value.concept_tags = t ? t.split(',').map(s => s.trim()).filter(Boolean) : []
})

const handleClose = () => emit('close')

const handleSave = async () => {
  try {
    saving.value = true

    if (assetType.value === 'lora' && form.value.trigger_mode === 'explicit' && !form.value.primary_trigger) {
      notify.warning('触发模式为 explicit 时，主触发词必填')
      return
    }

    const payload: Record<string, any> = {
      asset_type: assetType.value,
      filename: filename.value,
      schema_version: 'v1.1',
      display_name: form.value.display_name,
      architecture_family: form.value.architecture_family || undefined,
      compatible_with: form.value.compatible_with,
      user_notes: form.value.user_notes,
    }

    if (assetType.value === 'lora') {
      payload.semantic_role = form.value.semantic_role || undefined
      payload.trigger_mode = form.value.trigger_mode
      payload.primary_trigger = form.value.primary_trigger || undefined
      payload.alternative_triggers = form.value.alternative_triggers
      payload.concept_tags = form.value.concept_tags
      payload.trigger_placement = form.value.trigger_placement
      payload.strength_default = form.value.strength_default
      payload.strength_range_max = form.value.strength_range_max
    }

    if (assetType.value === 'checkpoint' || assetType.value === 'diffusion_model') {
      payload.base_model = form.value.base_model || undefined
      payload.recommended_sampler = form.value.recommended_sampler || undefined
      payload.recommended_scheduler = form.value.recommended_scheduler || undefined
      payload.recommended_steps = form.value.recommended_steps
      payload.recommended_cfg = form.value.recommended_cfg
    }

    const response = await axios.post('/api/assets/metadata', {
      asset_type: assetType.value,
      filename: filename.value,
      metadata: payload,
    })

    if (response.data.success) {
      notify.success('资产元数据保存成功！')
      emit('saved')
      emit('close')
    } else {
      notify.error('保存失败: ' + response.data.error)
    }
  } catch (error: any) {
    console.error('保存资产元数据失败:', error)
    const msg = error.response?.data?.error || error.message
    notify.error('保存失败: ' + msg)
  } finally {
    saving.value = false
  }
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
.bg-gray-700\/50 { background-color: var(--color-surface-card-alt); }
.hover\:bg-gray-600:hover { background-color: var(--color-surface-card-hover); }

/* Border */
.border-cyan-500\/30,
.border-cyan-500\/20,
.border-gray-600 { border-color: var(--color-border-card); }
.border-cyan-500\/50 { border-color: var(--color-brand-primary); }

/* Text */
.text-white { color: var(--color-text-heading); }
.text-gray-400 { color: var(--color-text-muted); }
.text-gray-300 { color: var(--color-text-body); }
.text-gray-500 { color: var(--color-text-muted); }
.text-cyan-400 { color: var(--color-text-link); }
.text-cyan-300 { color: var(--color-brand-primary); }

/* Placeholder */
.placeholder-gray-500::placeholder { color: var(--color-text-placeholder); }

/* Brand buttons */
.bg-cyan-500\/20 { background-color: var(--color-brand-primary-soft); }
.bg-cyan-500 { background-color: var(--color-brand-primary); }
.hover\:bg-cyan-400:hover { background-color: var(--color-brand-primary-hover); }
.text-black { color: var(--color-text-on-brand); }

/* Focus */
.focus\:border-cyan-500:focus { border-color: var(--color-border-focus); }

/* Disabled */
.disabled\:bg-gray-700:disabled { background-color: var(--color-surface-muted); }
.disabled\:text-gray-500:disabled { color: var(--color-text-muted); }

/* Hover border */
.hover\:border-cyan-500\/30:hover { border-color: var(--color-border-input); }

/* Warning colors */
.bg-yellow-500\/10 { background-color: var(--color-status-warning-soft); }
.border-yellow-500\/30 { border-color: var(--color-status-warning-border); }
.text-yellow-400 { color: var(--color-status-warning); }

/* Success / Emerald */
.bg-emerald-500\/10 { background-color: var(--color-status-success-soft); }
.border-emerald-500\/20 { border-color: var(--color-status-success-border); }
.text-emerald-300 { color: var(--color-status-success); }

/* Bottom bar border */
.border-t { border-color: var(--color-border-card); }
</style>
