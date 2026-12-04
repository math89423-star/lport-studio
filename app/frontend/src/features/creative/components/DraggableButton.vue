<!-- frontend/src/features/creative/components/DraggableButton.vue -->
<script setup lang="ts">
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'
import { ref, onMounted, onUnmounted } from 'vue'

interface Props {
  icon: string
  initialX?: number
  initialY?: number
  color?: string
  storageKey?: string
}

const props = withDefaults(defineProps<Props>(), {
  initialX: 100,
  initialY: 100,
  color: 'var(--color-brand-primary)',
  storageKey: 'draggable-button-pos'
})

const emit = defineEmits<{
  click: []
}>()

const buttonRef = ref<HTMLElement | null>(null)
const isDragging = ref(false)
const position = ref({ x: props.initialX, y: props.initialY })
const dragStart = ref({ x: 0, y: 0 })
const hasMoved = ref(false)

// 从 localStorage 加载位置
onMounted(() => {
  const saved = safeLocalStorage.getItem(props.storageKey)
  if (saved) {
    try {
      const parsed = JSON.parse(saved)
      position.value = parsed
    } catch (e) {
      console.error('Failed to parse saved position:', e)
    }
  }
})

// 保存位置到 localStorage
function savePosition() {
  safeLocalStorage.setItem(props.storageKey, JSON.stringify(position.value))
}

// 开始拖动
function handleMouseDown(e: MouseEvent) {
  isDragging.value = true
  hasMoved.value = false
  dragStart.value = {
    x: e.clientX - position.value.x,
    y: e.clientY - position.value.y
  }
  document.addEventListener('mousemove', handleMouseMove)
  document.addEventListener('mouseup', handleMouseUp)
  e.preventDefault()
}

// 拖动中
function handleMouseMove(e: MouseEvent) {
  if (!isDragging.value) return

  hasMoved.value = true

  const newX = e.clientX - dragStart.value.x
  const newY = e.clientY - dragStart.value.y

  // 限制在视口内
  const maxX = window.innerWidth - 60
  const maxY = window.innerHeight - 60

  position.value = {
    x: Math.max(0, Math.min(newX, maxX)),
    y: Math.max(0, Math.min(newY, maxY))
  }
}

// 结束拖动
function handleMouseUp() {
  if (isDragging.value) {
    isDragging.value = false
    if (hasMoved.value) {
      savePosition()
    }
    document.removeEventListener('mousemove', handleMouseMove)
    document.removeEventListener('mouseup', handleMouseUp)
  }
}

// 点击事件（区分拖动和点击）
function handleClick(e: MouseEvent) {
  // 如果刚刚拖动过，不触发点击
  if (hasMoved.value) {
    e.preventDefault()
    return
  }
  emit('click')
}

// 清理事件监听
onUnmounted(() => {
  document.removeEventListener('mousemove', handleMouseMove)
  document.removeEventListener('mouseup', handleMouseUp)
})
</script>

<template>
  <button
    ref="buttonRef"
    class="draggable-button"
    :class="{ dragging: isDragging }"
    :style="{
      left: `${position.x}px`,
      top: `${position.y}px`,
      '--button-color': color
    }"
    @mousedown="handleMouseDown"
    @click="handleClick"
  >
    <span class="button-icon">{{ icon }}</span>
  </button>
</template>

<style scoped>
.draggable-button {
  position: fixed;
  width: 60px;
  height: 60px;
  border-radius: 50%;
  background: linear-gradient(135deg, rgba(var(--button-color-rgb), 0.2) 0%, rgba(var(--button-color-rgb), 0.3) 100%);
  border: 2px solid var(--button-color);
  color: var(--button-color);
  font-size: 28px;
  cursor: grab;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 20px rgba(var(--button-color-rgb), 0.3);
  transition: all 0.3s ease;
  z-index: 900;
  user-select: none;
}

.draggable-button:hover {
  transform: scale(1.05);
  box-shadow: 0 8px 30px rgba(var(--button-color-rgb), 0.5);
}

.draggable-button.dragging {
  cursor: grabbing;
  transform: scale(1.1);
  box-shadow: 0 12px 40px rgba(var(--button-color-rgb), 0.6);
  transition: none;
}

.button-icon {
  font-size: 28px;
  pointer-events: none;
}

/* 为不同颜色设置 RGB 变量 */
.draggable-button {
  --button-color-rgb: 0, 255, 255; /* 默认青色 */
}
</style>
