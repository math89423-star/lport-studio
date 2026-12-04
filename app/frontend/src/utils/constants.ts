// frontend/src/utils/constants.ts
import { ref, watch } from 'vue'
export const globalExecutionProgress = ref(0)
export const globalExecutingNodeId = ref<string | null>(null)

const savedLang = localStorage.getItem('ai_platform_lang')
export const globalShowChinese = ref(savedLang ? savedLang === 'zh' : true)

watch(globalShowChinese, (val) => {
  localStorage.setItem('ai_platform_lang', val ? 'zh' : 'en')
})

export const NODE_TRANSLATIONS: Record<string, string> = {
  "CheckpointLoaderSimple": "大模型加载器 (简易)",
  "CheckpointLoader": "大模型加载器 (进阶)",
  "CLIPTextEncode": "CLIP 文本编码 (提示词)",
  "EmptyLatentImage": "空 Latent 图像",
  "KSampler": "K 采样器",
  "KSamplerAdvanced": "K 采样器 (进阶)",
  "VAEDecode": "VAE 解码",
  "VAEEncode": "VAE 编码",
  "SaveImage": "保存图像",
  "LoadImage": "加载图像",
  "PreviewImage": "预览图像",
  "LoraLoader": "LoRA 加载器",
  "ControlNetLoader": "ControlNet 加载器",
  "ControlNetApply": "应用 ControlNet",
  "ControlNetApplyAdvanced": "应用 ControlNet (进阶)",
  "UpscaleModelLoader": "放大模型加载器",
  "ImageUpscaleWithModel": "图像放大 (模型)",
  "LatentUpscale": "Latent 放大",
  "LatentUpscaleBy": "Latent 放大 (按比例)",
  "ConditioningCombine": "条件组合",
  "ConditioningSetArea": "条件区域设置",
  "CLIPSetLastLayer": "CLIP 停止层",
  "ImageScale": "图像缩放",
  "ImageScaleBy": "图像缩放 (按比例)",
  "ImageCrop": "图像裁剪",
  "ImagePadForOutpaint": "图像外绘填充"
}

export const PARAM_TRANSLATIONS: Record<string, string> = {
  "ckpt_name": "大模型 (Checkpoint)",
  "lora_name": "LoRA 模型 (LoRA)",
  "control_net_name": "控制网模型 (ControlNet)",
  "seed": "随机种子 (Seed)",
  "steps": "采样步数 (Steps)",
  "cfg": "提示词引导系数 (CFG Scale)",
  "sampler_name": "采样方法 (Sampler)",
  "scheduler": "调度器 (Scheduler)",
  "denoise": "降噪强度 (Denoise)",
  "width": "图像宽度 (Width)",
  "height": "图像高度 (Height)",
  "batch_size": "批次大小 (Batch Size)",
  "text": "文本提示词 (Prompt)",
  "strength": "应用权重 (Strength)",
  "strength_model": "模型权重 (Model Strength)",
  "strength_clip": "CLIP 权重 (CLIP Strength)",
  "image": "输入图像 (Image)",
  "model_name": "放大模型 (Upscale Model)"
}