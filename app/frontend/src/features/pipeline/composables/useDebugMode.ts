/**
 * 共享 Debug 模式状态（模块级单例）
 *
 * 用于 PipelineCustomNode 输出端口过滤 和 Toolbar debug 开关。
 * 不需要 provide/inject 链路——一个 canvas 级别全局 boolean 就够了。
 */
import { ref } from 'vue'

const debugMode = ref(false)

export function useDebugMode() {
  return { debugMode }
}
