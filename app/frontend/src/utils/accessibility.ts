// 无障碍工具函数

let idCounter = 0
export function generateId(prefix: string = 'a11y'): string {
  return `${prefix}-${++idCounter}`
}

export function handleKeyboardNavigation(
  e: KeyboardEvent,
  options: {
    onEnter?: () => void
    onSpace?: () => void
    onEscape?: () => void
    onArrowUp?: () => void
    onArrowDown?: () => void
  }
) {
  switch (e.key) {
    case 'Enter':
      options.onEnter?.()
      break
    case ' ':
      e.preventDefault()
      options.onSpace?.()
      break
    case 'Escape':
      options.onEscape?.()
      break
    case 'ArrowUp':
      e.preventDefault()
      options.onArrowUp?.()
      break
    case 'ArrowDown':
      e.preventDefault()
      options.onArrowDown?.()
      break
  }
}

export function trapFocus(element: HTMLElement) {
  const focusableElements = element.querySelectorAll<HTMLElement>(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
  )

  const firstElement = focusableElements[0]
  const lastElement = focusableElements[focusableElements.length - 1]

  function handleKeyDown(e: KeyboardEvent) {
    if (e.key !== 'Tab') return

    if (e.shiftKey) {
      if (document.activeElement === firstElement) {
        e.preventDefault()
        lastElement?.focus()
      }
    } else {
      if (document.activeElement === lastElement) {
        e.preventDefault()
        firstElement?.focus()
      }
    }
  }

  element.addEventListener('keydown', handleKeyDown)

  return () => {
    element.removeEventListener('keydown', handleKeyDown)
  }
}

export function announce(message: string, priority: 'polite' | 'assertive' = 'polite') {
  const announcer = document.getElementById('a11y-announcer')
  if (announcer) {
    announcer.setAttribute('aria-live', priority)
    announcer.textContent = message

    setTimeout(() => {
      announcer.textContent = ''
    }, 1000)
  }
}

export function createAnnouncer() {
  if (document.getElementById('a11y-announcer')) return

  const announcer = document.createElement('div')
  announcer.id = 'a11y-announcer'
  announcer.setAttribute('role', 'status')
  announcer.setAttribute('aria-live', 'polite')
  announcer.setAttribute('aria-atomic', 'true')
  announcer.style.cssText = `
    position: absolute;
    left: -10000px;
    width: 1px;
    height: 1px;
    overflow: hidden;
  `
  document.body.appendChild(announcer)
}

export function useAccessibility() {
  return {
    generateId,
    handleKeyboardNavigation,
    trapFocus,
    announce,
    createAnnouncer
  }
}
