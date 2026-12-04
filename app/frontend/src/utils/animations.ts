// 动画时长配置（毫秒）
export const animationDuration = {
  instant: 0,
  fast: 150,
  normal: 250,
  slow: 350,
  slower: 500
} as const

// 缓动函数配置
export const animationEasing = {
  linear: 'linear',
  easeIn: 'cubic-bezier(0.4, 0, 1, 1)',
  easeOut: 'cubic-bezier(0, 0, 0.2, 1)',
  easeInOut: 'cubic-bezier(0.4, 0, 0.2, 1)',
  spring: 'cubic-bezier(0.34, 1.56, 0.64, 1)'
} as const

// 动画预设
export const animationPresets = {
  // 淡入淡出
  fade: {
    enter: {
      opacity: 0
    },
    enterActive: {
      transition: `opacity ${animationDuration.normal}ms ${animationEasing.easeOut}`
    },
    leave: {
      opacity: 1
    },
    leaveActive: {
      transition: `opacity ${animationDuration.fast}ms ${animationEasing.easeIn}`,
      opacity: 0
    }
  },

  // 滑入滑出（从上）
  slideDown: {
    enter: {
      opacity: 0,
      transform: 'translateY(-20px)'
    },
    enterActive: {
      transition: `all ${animationDuration.normal}ms ${animationEasing.easeOut}`
    },
    leave: {
      opacity: 1,
      transform: 'translateY(0)'
    },
    leaveActive: {
      transition: `all ${animationDuration.fast}ms ${animationEasing.easeIn}`,
      opacity: 0,
      transform: 'translateY(-20px)'
    }
  },

  // 滑入滑出（从下）
  slideUp: {
    enter: {
      opacity: 0,
      transform: 'translateY(20px)'
    },
    enterActive: {
      transition: `all ${animationDuration.normal}ms ${animationEasing.easeOut}`
    },
    leave: {
      opacity: 1,
      transform: 'translateY(0)'
    },
    leaveActive: {
      transition: `all ${animationDuration.fast}ms ${animationEasing.easeIn}`,
      opacity: 0,
      transform: 'translateY(20px)'
    }
  },

  // 缩放
  scale: {
    enter: {
      opacity: 0,
      transform: 'scale(0.95)'
    },
    enterActive: {
      transition: `all ${animationDuration.normal}ms ${animationEasing.easeOut}`
    },
    leave: {
      opacity: 1,
      transform: 'scale(1)'
    },
    leaveActive: {
      transition: `all ${animationDuration.fast}ms ${animationEasing.easeIn}`,
      opacity: 0,
      transform: 'scale(0.95)'
    }
  },

  // 弹簧效果
  spring: {
    enter: {
      opacity: 0,
      transform: 'scale(0.8)'
    },
    enterActive: {
      transition: `all ${animationDuration.slow}ms ${animationEasing.spring}`
    },
    leave: {
      opacity: 1,
      transform: 'scale(1)'
    },
    leaveActive: {
      transition: `all ${animationDuration.fast}ms ${animationEasing.easeIn}`,
      opacity: 0,
      transform: 'scale(0.8)'
    }
  }
} as const

// CSS 类名生成
export function getAnimationClasses(preset: keyof typeof animationPresets) {
  return {
    enterFromClass: 'animation-enter-from',
    enterActiveClass: 'animation-enter-active',
    enterToClass: 'animation-enter-to',
    leaveFromClass: 'animation-leave-from',
    leaveActiveClass: 'animation-leave-active',
    leaveToClass: 'animation-leave-to'
  }
}

// 生成 CSS 变量
export function generateAnimationCSS() {
  return `
:root {
  --animation-duration-instant: ${animationDuration.instant}ms;
  --animation-duration-fast: ${animationDuration.fast}ms;
  --animation-duration-normal: ${animationDuration.normal}ms;
  --animation-duration-slow: ${animationDuration.slow}ms;
  --animation-duration-slower: ${animationDuration.slower}ms;

  --animation-easing-linear: ${animationEasing.linear};
  --animation-easing-ease-in: ${animationEasing.easeIn};
  --animation-easing-ease-out: ${animationEasing.easeOut};
  --animation-easing-ease-in-out: ${animationEasing.easeInOut};
  --animation-easing-spring: ${animationEasing.spring};
}

/* 淡入淡出 */
.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.fade-enter-active {
  transition: opacity var(--animation-duration-normal) var(--animation-easing-ease-out);
}

.fade-leave-active {
  transition: opacity var(--animation-duration-fast) var(--animation-easing-ease-in);
}

/* 滑入滑出（从上） */
.slide-down-enter-from,
.slide-down-leave-to {
  opacity: 0;
  transform: translateY(-20px);
}

.slide-down-enter-active {
  transition: all var(--animation-duration-normal) var(--animation-easing-ease-out);
}

.slide-down-leave-active {
  transition: all var(--animation-duration-fast) var(--animation-easing-ease-in);
}

/* 滑入滑出（从下） */
.slide-up-enter-from,
.slide-up-leave-to {
  opacity: 0;
  transform: translateY(20px);
}

.slide-up-enter-active {
  transition: all var(--animation-duration-normal) var(--animation-easing-ease-out);
}

.slide-up-leave-active {
  transition: all var(--animation-duration-fast) var(--animation-easing-ease-in);
}

/* 缩放 */
.scale-enter-from,
.scale-leave-to {
  opacity: 0;
  transform: scale(0.95);
}

.scale-enter-active {
  transition: all var(--animation-duration-normal) var(--animation-easing-ease-out);
}

.scale-leave-active {
  transition: all var(--animation-duration-fast) var(--animation-easing-ease-in);
}

/* 弹簧效果 */
.spring-enter-from,
.spring-leave-to {
  opacity: 0;
  transform: scale(0.8);
}

.spring-enter-active {
  transition: all var(--animation-duration-slow) var(--animation-easing-spring);
}

.spring-leave-active {
  transition: all var(--animation-duration-fast) var(--animation-easing-ease-in);
}
`
}
