// composables/useLoadingStages.ts — 多阶段计时器驱动加载进度
//
// 后端无 SSE/WebSocket，工具调用在单个 HTTP 请求内完成。此 composable 用计时器
// 模拟多阶段进度，给用户明确的视觉反馈。阶段文本随时间自动切换。
//
// 用法:
//   const loadingStage = ref('')
//   const loadingElapsed = ref(0)
//   const loadingStages = useLoadingStages(loadingStage, loadingElapsed)
//   loadingStages.start('vlm')   // 图片解析 → 思考 → 生成
//   loadingStages.start('chat')  // 思考 → 分析 → 生成
//   loadingStages.stop()

import { ref, onUnmounted } from 'vue'

// ── 阶段定义 ──

export interface LoadingStageDef {
  /** 此阶段开始的秒数阈值 */
  time: number
  /** 显示文本 */
  text: string
}

export type LoadingPhase = 'upload' | 'vlm' | 'chat' | 'search' | 'tool'

const STAGES: Record<LoadingPhase, LoadingStageDef[]> = {
  upload: [
    { time: 0, text: '正在上传资料...' },
    { time: 15, text: '上传较慢，请稍候...' },
  ],
  vlm: [
    { time: 0, text: 'VLM 正在解析图片...' },
    { time: 3, text: '正在思考...' },
    { time: 10, text: '正在分析上下文...' },
    { time: 20, text: '正在生成回复...' },
    { time: 40, text: '即将完成，请稍候...' },
    { time: 60, text: '处理时间较长，仍在生成中...' },
  ],
  chat: [
    { time: 0, text: '正在思考...' },
    { time: 8, text: '正在分析上下文...' },
    { time: 20, text: '正在生成回复...' },
    { time: 40, text: '即将完成，请稍候...' },
    { time: 60, text: '处理时间较长，仍在生成中...' },
  ],
  search: [
    { time: 0, text: '正在分析问题...' },
    { time: 3, text: '正在联网搜索...' },
    { time: 10, text: '正在整理信息...' },
    { time: 20, text: '正在生成回复...' },
    { time: 40, text: '即将完成，请稍候...' },
    { time: 60, text: '搜索时间较长，仍在进行中...' },
  ],
  tool: [
    { time: 0, text: '正在执行工具...' },
    { time: 10, text: '工具执行中，请稍候...' },
    { time: 30, text: '工具执行时间较长，仍在运行...' },
    { time: 60, text: '等待工具完成...' },
  ],
}

// ── composable ──

export function useLoadingStages(
  stageRef?: import('vue').Ref<string>,
  elapsedRef?: import('vue').Ref<number>,
) {
  // 使用外部引用（如果提供），否则使用内部 ref
  const stage = stageRef ?? ref('')
  const elapsed = elapsedRef ?? ref(0)
  const currentPhase = ref<LoadingPhase | null>(null)

  let timer: ReturnType<typeof setInterval> | null = null

  /** 切换到指定阶段，重置计时 */
  function start(phase: LoadingPhase): void {
    stop()
    currentPhase.value = phase
    elapsed.value = 0
    stage.value = STAGES[phase][0].text
    timer = setInterval(tick, 1000)
  }

  /** 每秒钟递增计时，达到阈值时切换阶段文本 */
  function tick(): void {
    elapsed.value++
    const stages = STAGES[currentPhase.value!]
    for (let i = stages.length - 1; i >= 0; i--) {
      if (elapsed.value >= stages[i].time) {
        stage.value = stages[i].text
        break
      }
    }
  }

  /** 停止计时器，重置状态 */
  function stop(): void {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    stage.value = ''
    elapsed.value = 0
    currentPhase.value = null
  }

  // 组件卸载时自动清理
  onUnmounted(stop)

  return { currentPhase, start, stop }
}
