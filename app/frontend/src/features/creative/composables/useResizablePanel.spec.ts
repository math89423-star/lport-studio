import { describe, it, expect, beforeEach, vi } from 'vitest'
import { ref } from 'vue'
import { useResizablePanel } from './useResizablePanel'

describe('useResizablePanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should initialize with resizing as null', () => {
    const leftWidth = ref(220)
    const rightWidth = ref(320)
    const constraints = {
      minLeft: 180,
      maxLeft: 360,
      minRight: 240,
      maxRight: 520,
      minCenter: 480
    }

    const { resizing } = useResizablePanel(leftWidth, rightWidth, constraints)

    expect(resizing.value).toBeNull()
  })

  it('should set resizing side when startResize is called', () => {
    const leftWidth = ref(220)
    const rightWidth = ref(320)
    const constraints = {
      minLeft: 180,
      maxLeft: 360,
      minRight: 240,
      maxRight: 520,
      minCenter: 480
    }

    const { resizing, startResize } = useResizablePanel(leftWidth, rightWidth, constraints)

    const mockEvent = new MouseEvent('mousedown')
    startResize('left', mockEvent)
    expect(resizing.value).toBe('left')

    startResize('right', mockEvent)
    expect(resizing.value).toBe('right')
  })

  it('should call onResizeEnd callback when provided', () => {
    const leftWidth = ref(220)
    const rightWidth = ref(320)
    const constraints = {
      minLeft: 180,
      maxLeft: 360,
      minRight: 240,
      maxRight: 520,
      minCenter: 480
    }
    const onResizeEnd = vi.fn()

    const { startResize } = useResizablePanel(leftWidth, rightWidth, constraints, onResizeEnd)

    const mockEvent = new MouseEvent('mousedown')
    startResize('left', mockEvent)

    // Simulate mouseup event
    const mouseUpEvent = new MouseEvent('mouseup')
    window.dispatchEvent(mouseUpEvent)

    expect(onResizeEnd).toHaveBeenCalled()
  })

  it('should update leftWidth on mouse move when resizing left', () => {
    const leftWidth = ref(220)
    const rightWidth = ref(320)
    const constraints = {
      minLeft: 180,
      maxLeft: 360,
      minRight: 240,
      maxRight: 520,
      minCenter: 480
    }

    // Mock window.innerWidth
    Object.defineProperty(window, 'innerWidth', {
      writable: true,
      configurable: true,
      value: 1920
    })

    const { startResize } = useResizablePanel(leftWidth, rightWidth, constraints)

    const mockEvent = new MouseEvent('mousedown')
    startResize('left', mockEvent)

    // Simulate mouse move
    const mouseMoveEvent = new MouseEvent('mousemove', { clientX: 250 })
    window.dispatchEvent(mouseMoveEvent)

    expect(leftWidth.value).toBe(250)
  })

  it('should clamp leftWidth to constraints', () => {
    const leftWidth = ref(220)
    const rightWidth = ref(320)
    const constraints = {
      minLeft: 180,
      maxLeft: 360,
      minRight: 240,
      maxRight: 520,
      minCenter: 480
    }

    Object.defineProperty(window, 'innerWidth', {
      writable: true,
      configurable: true,
      value: 1920
    })

    const { startResize } = useResizablePanel(leftWidth, rightWidth, constraints)

    const mockEvent = new MouseEvent('mousedown')
    startResize('left', mockEvent)

    // Try to resize below minimum
    const mouseMoveEvent1 = new MouseEvent('mousemove', { clientX: 100 })
    window.dispatchEvent(mouseMoveEvent1)
    expect(leftWidth.value).toBe(180) // clamped to minLeft

    // Try to resize above maximum
    const mouseMoveEvent2 = new MouseEvent('mousemove', { clientX: 500 })
    window.dispatchEvent(mouseMoveEvent2)
    expect(leftWidth.value).toBeLessThanOrEqual(360) // clamped to maxLeft
  })
})
