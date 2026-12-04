// frontend/src/features/creative/composables/useImageGeneration.ts

import { ref } from 'vue'
import type { ParamValues, GenerationResult } from '../types'
import { get, post, API_BASE } from '../../../utils/request'

export function useImageGeneration() {
    const generating = ref(false)
    const submitting = ref(false)
    const progress = ref(0)
    const currentResult = ref<GenerationResult | null>(null)
    const history = ref<GenerationResult[]>([])

    // 生成图像
    // onTaskCreated 回调在 POST 返回 task_id 后立即触发，用于前端队列即时反馈
    async function generate(params: ParamValues, mode: 'txt2img' | 'img2img' | 'inpaint' | 'template' | 'cloud_image' | 'cloud_image_edit' = 'txt2img', templateId?: string, instanceId?: number | null, displayName?: string, onTaskCreated?: (taskId: string) => void) {
        generating.value = true
        submitting.value = true
        progress.value = 0

        const startTime = Date.now()

        try {
            // 构建 API 路径和请求体
            let apiPath = `${API_BASE}/api/generate/${mode}`
            let requestBody: any = { ...params }

            // 云端图像文生图
            if (mode === 'cloud_image') {
                apiPath = `${API_BASE}/api/generate/cloud-image`
                requestBody = { ...params, display_name: displayName || '' }
                if (templateId) {
                    requestBody.template_id = templateId
                }
            }

            // 云端图像图生图 — 走 /cloud-image-edit (JSON + base64)
            else if (mode === 'cloud_image_edit') {
                apiPath = `${API_BASE}/api/generate/cloud-image-edit`

                // reference_images 可能是 string[]（旧）或 {data, name}[]（新）
                const rawRefs = Array.isArray(params.reference_images) ? params.reference_images : []
                const normalized = rawRefs.reduce<Array<{ data: string; name: string }>>((acc, item: any) => {
                    if (typeof item === 'string' && item) {
                        acc.push({ data: item, name: '' })
                    } else if (item && typeof item === 'object' && typeof item.data === 'string' && item.data) {
                        acc.push({ data: item.data, name: typeof item.name === 'string' ? item.name : '' })
                    }
                    return acc
                }, [])

                const dataList = normalized.map(x => x.data)
                const nameList = normalized.map(x => x.name)

                // 垫图：模板专属 input_image 优先，其次 reference_images 首图
                // （GPT 模板无 input_image 键，行为不变）
                const padImg = (typeof params.input_image === 'string' && params.input_image)
                    ? params.input_image
                    : undefined
                const [firstImg, ...restImgs] = dataList
                const padImage = padImg || firstImg
                const extraImgs = padImg ? dataList : restImgs

                requestBody = {
                    prompt: params.prompt,
                    model: params.model,
                    size: params.size,
                    quality: params.quality,
                    n: params.n,
                    background: params.background,
                    moderation: params.moderation,
                    display_name: displayName || '',
                    ...(templateId ? { template_id: templateId } : {}),
                    ...(padImage ? { image: padImage } : {}),
                    ...(extraImgs.length ? { images: extraImgs } : {}),
                    ...(params.mask_image ? { mask: params.mask_image } : {}),
                    // NovelAI 等模板的额外可填参数直通（GPT 模板无这些键，行为不变）
                    ...(['steps', 'scale', 'sampler', 'seed', 'strength', 'noise', 'negative_prompt', 'uc']
                        .reduce((acc: any, k: string) => {
                            if (params[k] !== undefined && params[k] !== null && params[k] !== '') acc[k] = params[k]
                            return acc
                        }, {})),
                    // 名字数组与 dataList 顺序对齐；后端持久化到 execution_snapshot
                    ...(nameList.some(n => n) ? { reference_image_names: nameList } : {}),
                }
            }

            // 模板模式特殊处理
            else if (mode === 'template' && templateId) {
                apiPath = `${API_BASE}/api/generate/template`

                // 🔧 BUG-103 修复：检查 params 中是否有 image_upload 类型的参数（base64 图片）
                // 将图片数据提升到顶层 image 字段，避免在 params 中传输大量 base64 数据
                let imageData = null
                const cleanedParams = { ...params }

                for (const [key, value] of Object.entries(cleanedParams)) {
                    if (typeof value === 'string' && value.startsWith('data:image/')) {
                        imageData = value
                        delete cleanedParams[key]  // 从 params 中删除，避免重复传输
                        console.log(`[BUG-103] 提取图片参数: ${key}`)
                        break  // 只处理第一个图片（当前版本限制）
                    }
                }

                requestBody = {
                    template_id: templateId,
                    params: cleanedParams,
                    display_name: displayName || '',
                    ...(instanceId != null && instanceId !== -1 ? { target_probe_id: instanceId } : {}),
                    ...(imageData && { image: imageData })  // 如果有图片，添加到顶层
                }
            }

            // 调用后端 API（post() 已在 request.ts 内调用 response.json()，返回解析后的 JSON）
            const result = await post<any>(apiPath, requestBody)
            const data = (result as any).data || result

            const taskId = data.task_id || data.data?.task_id
            const taskIdStr = data.id || data.data?.id

            submitting.value = false

            // 如果返回 task_id，轮询任务状态
            if (taskId) {
                // 🔔 立即通知调用方任务已创建，用于前端队列即时反馈
                if (onTaskCreated) {
                    onTaskCreated(taskId)
                }

                const result = await pollTaskStatus(taskId)

                const duration = (Date.now() - startTime) / 1000

                const generationResult: GenerationResult = {
                    id: taskId,
                    image: result.image_url || result.image,
                    params: { ...params },
                    timestamp: Date.now(),
                    duration
                }

                currentResult.value = generationResult
                history.value.unshift(generationResult)

                // 限制历史记录数量
                if (history.value.length > 20) {
                    history.value = history.value.slice(0, 20)
                }

                return generationResult
            } else {
                // 直接返回结果
                const duration = (Date.now() - startTime) / 1000

                const generationResult: GenerationResult = {
                    id: taskIdStr || Date.now().toString(),
                    image: data.image_url || data.image,
                    params: { ...params },
                    timestamp: Date.now(),
                    duration
                }

                currentResult.value = generationResult
                history.value.unshift(generationResult)

                if (history.value.length > 20) {
                    history.value = history.value.slice(0, 20)
                }

                return generationResult
            }

        } catch (error: any) {
            console.error('Generation failed:', error)

            // 触发错误提示
            window.dispatchEvent(new CustomEvent('show-error-dialog', {
                detail: {
                    title: '生成失败',
                    message: error.message || '未知错误',
                    suggestion: '请检查网络连接和后端服务状态'
                }
            }))

            throw error

        } finally {
            generating.value = false
            submitting.value = false
            progress.value = 0
        }
    }

    // 轮询任务状态
    const POLLING_CONFIG = {
        MAX_ATTEMPTS: 600,
        RETRY_INTERVAL_MS: 1000
    }

    async function pollTaskStatus(taskId: string, maxAttempts = POLLING_CONFIG.MAX_ATTEMPTS): Promise<any> {
        for (let i = 0; i < maxAttempts; i++) {
            const raw = await get<any>(`/api/generate/status/${taskId}`)
            const data = raw.data || raw

            if (data.status === 'completed') {
                progress.value = 100
                return data
            } else if (data.status === 'failed') {
                throw new Error(data.error_message || '任务失败')
            }

            // 更新进度
            progress.value = Math.min(90, (i / maxAttempts) * 100)

            // 等待后重试
            await new Promise(resolve => setTimeout(resolve, POLLING_CONFIG.RETRY_INTERVAL_MS))
        }

        throw new Error('任务超时')
    }

    // 取消生成
    async function cancel() {
        // TODO: 实现取消逻辑
        generating.value = false
        progress.value = 0
    }

    // 清空历史
    function clearHistory() {
        history.value = []
        currentResult.value = null
    }

    return {
        generating,
        submitting,
        progress,
        currentResult,
        history,
        generate,
        cancel,
        clearHistory
    }
}
