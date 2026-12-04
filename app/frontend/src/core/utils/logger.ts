/**
 * 开发环境日志工具
 * 生产环境自动禁用日志输出
 */

const isDev = import.meta.env.DEV

export const logger = {
  log(...args: any[]) {
    if (isDev) {
      console.log(...args)
    }
  },

  warn(...args: any[]) {
    if (isDev) {
      console.warn(...args)
    }
  },

  error(...args: any[]) {
    // 错误日志在生产环境也保留
    console.error(...args)
  },

  debug(...args: any[]) {
    if (isDev) {
      console.debug(...args)
    }
  },

  info(...args: any[]) {
    if (isDev) {
      console.info(...args)
    }
  }
}
