import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useThreeColumnLayout } from './useThreeColumnLayout'

describe('useThreeColumnLayout', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('should initialize with default values', () => {
    const { leftWidth, rightWidth } = useThreeColumnLayout(
      'test_layout',
      { leftWidth: 220, rightWidth: 320 },
      { minLeft: 180, maxLeft: 360, minRight: 240, maxRight: 520, minCenter: 480 }
    )

    expect(leftWidth.value).toBe(220)
    expect(rightWidth.value).toBe(320)
  })

  it('should load layout from localStorage', () => {
    const savedLayout = { leftWidth: 250, rightWidth: 350 }
    localStorage.setItem('test_layout', JSON.stringify(savedLayout))

    const { leftWidth, rightWidth, loadLayout } = useThreeColumnLayout(
      'test_layout',
      { leftWidth: 220, rightWidth: 320 },
      { minLeft: 180, maxLeft: 360, minRight: 240, maxRight: 520, minCenter: 480 }
    )

    loadLayout()

    expect(leftWidth.value).toBe(250)
    expect(rightWidth.value).toBe(350)
  })

  it('should clamp values to constraints when loading', () => {
    const savedLayout = { leftWidth: 100, rightWidth: 600 }
    localStorage.setItem('test_layout', JSON.stringify(savedLayout))

    const { leftWidth, rightWidth, loadLayout } = useThreeColumnLayout(
      'test_layout',
      { leftWidth: 220, rightWidth: 320 },
      { minLeft: 180, maxLeft: 360, minRight: 240, maxRight: 520, minCenter: 480 }
    )

    loadLayout()

    expect(leftWidth.value).toBe(180) // clamped to minLeft
    expect(rightWidth.value).toBe(520) // clamped to maxRight
  })

  it('should save layout to localStorage', () => {
    const { leftWidth, rightWidth, saveLayout } = useThreeColumnLayout(
      'test_layout',
      { leftWidth: 220, rightWidth: 320 },
      { minLeft: 180, maxLeft: 360, minRight: 240, maxRight: 520, minCenter: 480 }
    )

    leftWidth.value = 280
    rightWidth.value = 400
    saveLayout()

    const saved = JSON.parse(localStorage.getItem('test_layout') || '{}')
    expect(saved.leftWidth).toBe(280)
    expect(saved.rightWidth).toBe(400)
  })

  it('should handle invalid localStorage data gracefully', () => {
    localStorage.setItem('test_layout', 'invalid json')

    const { leftWidth, rightWidth, loadLayout } = useThreeColumnLayout(
      'test_layout',
      { leftWidth: 220, rightWidth: 320 },
      { minLeft: 180, maxLeft: 360, minRight: 240, maxRight: 520, minCenter: 480 }
    )

    loadLayout()

    // Should keep default values
    expect(leftWidth.value).toBe(220)
    expect(rightWidth.value).toBe(320)
  })
})
