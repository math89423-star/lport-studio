import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useFontScale } from './useFontScale'

describe('useFontScale', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('should initialize with default scale', () => {
    const { scale } = useFontScale('test_scale', 1.0)
    expect(scale.value).toBe(1.0)
  })

  it('should load scale from localStorage', () => {
    localStorage.setItem('test_scale', '1.5')

    const { scale, loadScale } = useFontScale('test_scale', 1.0)
    loadScale()

    expect(scale.value).toBe(1.5)
  })

  it('should clamp scale between 0.5 and 2.0', () => {
    localStorage.setItem('test_scale', '3.0')

    const { scale, loadScale } = useFontScale('test_scale', 1.0)
    loadScale()

    expect(scale.value).toBe(2.0) // clamped to max
  })

  it('should save scale to localStorage', () => {
    const { scale, saveScale } = useFontScale('test_scale', 1.0)

    scale.value = 1.2
    saveScale()

    expect(localStorage.getItem('test_scale')).toBe('1.2')
  })

  it('should increase scale by 0.1', () => {
    const { scale, increaseScale } = useFontScale('test_scale', 1.0)

    increaseScale()
    expect(scale.value).toBe(1.1)
  })

  it('should decrease scale by 0.1', () => {
    const { scale, decreaseScale } = useFontScale('test_scale', 1.0)

    decreaseScale()
    expect(scale.value).toBe(0.9)
  })

  it('should not increase beyond 2.0', () => {
    const { scale, setScale, increaseScale } = useFontScale('test_scale', 1.0)

    setScale(2.0)
    increaseScale()

    expect(scale.value).toBe(2.0)
  })

  it('should not decrease below 0.5', () => {
    const { scale, setScale, decreaseScale } = useFontScale('test_scale', 1.0)

    setScale(0.5)
    decreaseScale()

    expect(scale.value).toBe(0.5)
  })

  it('should reset scale to default', () => {
    const { scale, setScale, resetScale } = useFontScale('test_scale', 1.0)

    setScale(1.5)
    resetScale()

    expect(scale.value).toBe(1.0)
  })

  it('should handle invalid localStorage data', () => {
    localStorage.setItem('test_scale', 'invalid')

    const { scale, loadScale } = useFontScale('test_scale', 1.0)
    loadScale()

    expect(scale.value).toBe(1.0) // should keep default
  })
})
