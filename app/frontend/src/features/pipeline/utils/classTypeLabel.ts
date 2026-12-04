/**
 * class_type → 中文人话 映射表 + fallback 清洗
 *
 * 优先级：映射表 > camelCase 拆分 + 去后缀 > 原始 class_type
 */

const CLASS_TYPE_LABEL: Record<string, string> = {
  LoadImage: '加载图像',
  SaveImage: '保存图像',
  PreviewImage: '预览图像',
  KSampler: '采样器',
  KSamplerAdvanced: '高级采样器',
  CLIPTextEncode: 'CLIP 文本编码',
  CLIPTextEncodeSDXL: 'CLIP 文本编码 (SDXL)',
  CLIPTextEncodeSDXLRefiner: 'CLIP 文本编码 (Refiner)',
  VAEEncode: 'VAE 编码',
  VAEDecode: 'VAE 解码',
  VAEEncodeTiled: 'VAE 分块编码',
  VAEDecodeTiled: 'VAE 分块解码',
  ControlNetApply: 'ControlNet 应用',
  ControlNetApplyAdvanced: 'ControlNet 应用 (高级)',
  ControlNetLoader: 'ControlNet 加载',
  LoraLoader: 'LoRA 加载',
  CheckpointLoaderSimple: '模型加载',
  CLIPLoader: 'CLIP 加载',
  VAELoader: 'VAE 加载',
  UpscaleModelLoader: '放大模型加载',
  ImageScale: '图像缩放',
  ImageUpscaleWithModel: '图像放大',
  ConditioningCombine: '条件合并',
  ConditioningConcat: '条件拼接',
  ConditioningSetArea: '条件区域设置',
  ConditioningSetMask: '条件遮罩设置',
  EmptyLatentImage: '空潜空间',
  LatentUpscale: '潜空间放大',
  LatentUpscaleBy: '潜空间按比例放大',
  IPAdapterApply: 'IPAdapter 应用',
  CannyEdgePreprocessor: 'Canny 边缘',
  DepthAnythingV2Preprocessor: 'Depth Anything V2 深度图',
  MiDaSDepthMapPreprocessor: 'MiDaS 深度图',
  MiDaSNormalMapPreprocessor: 'MiDaS 法线图',
  OpenposePreprocessor: 'OpenPose 姿态',
  HEDPreprocessor: 'HED 软边缘',
  LineArtPreprocessor: '线稿',
  AnimeLineArtPreprocessor: '动漫线稿',
  Manga2AnimeLineArtPreprocessor: '漫转变线稿',
  ZoeDepthMapPreprocessor: 'Zoe 深度图',
  MeshGraphormerHandPreprocessor: '手部关键点',
  BAEAnimePreprocessor: 'BAE 动漫',
  TilePreprocessor: '分块预处理器',
  ScribblePreprocessor: '涂鸦预处理器',
  SegOfPreprocessor: '语义分割',
  OneFormerCOCOSemSegPreprocessor: 'COCO 语义分割',
  OneFormerADE20KSemSegPreprocessor: 'ADE20K 语义分割',
  DWPosePreprocessor: 'DW 姿态',
  MediaPipeFaceMeshPreprocessor: 'MediaPipe 面部',
  SAMPreprocessor: 'SAM 分割',
  ImageResize: '图像缩放',
  ImageScaleBy: '图像等比缩放',
  ImageBlend: '图像混合',
  ImageCompositeMasked: '图像遮罩合成',
  ImageToMask: '图像转遮罩',
  MaskToImage: '遮罩转图像',
  CropImage: '裁切图像',
  InvertMask: '反相遮罩',
  FeatherMask: '羽化遮罩',
  GrowMask: '扩展遮罩',
  BlurImage: '模糊图像',
  ColorCorrect: '色彩校正',
  Tonemap: '色调映射',
  Sharpen: '锐化',
  UnsharpMask: '反锐化遮罩',
}

/** 去尾缀 + 驼峰拆词 */
function cleanClassName(raw: string): string {
  let s = raw
  // 去常见技术后缀
  s = s.replace(/(Preprocessor|Estimator|Detector|Extractor|Encoder|Decoder|Loader|Applier)$/, '')
  // CamelCase / PascalCase 拆词（保留连字符和数字）
  s = s.replace(/([a-z])([A-Z])/g, '$1 $2')
  s = s.replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
  s = s.replace(/\s+/g, ' ').trim()
  return s || raw
}

export function classTypeLabel(raw: string | undefined | null): string | null {
  if (!raw) return null
  if (CLASS_TYPE_LABEL[raw]) return CLASS_TYPE_LABEL[raw]
  const cleaned = cleanClassName(raw)
  if (cleaned !== raw) return cleaned
  return raw
}
