// 路由切换进度条 — 零依赖，纯 CSS 动画驱动

import { ref } from 'vue'

export const progressActive = ref(false)

let hideTimer: ReturnType<typeof setTimeout> | null = null

export function startProgress() {
  progressActive.value = true
}

export function doneProgress() {
  // 微延迟让进度条走完视觉动画
  if (hideTimer) clearTimeout(hideTimer)
  hideTimer = setTimeout(() => {
    progressActive.value = false
  }, 400)
}
