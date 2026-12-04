import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // dev/preview 的 /api 代理目标（本机后端 5000 不对外暴露，开发态经前端容器 nginx 反代）
  // 解析顺序: 命令行 env DEV_API_PROXY_TARGET > .env 文件同名项 > 兜底 127.0.0.1:5000
  // 不用 VITE_ 前缀: 该前缀会被注入客户端产物, 让前端拿到绝对地址并引发跨源问题
  const env = loadEnv(mode, __dirname, '')
  const apiTarget =
    process.env.DEV_API_PROXY_TARGET ||
    env.DEV_API_PROXY_TARGET ||
    'http://127.0.0.1:5000'

  const apiProxy = () => ({
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      secure: false
    }
  })

  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src')
      }
    },
    server: {
      host: '127.0.0.1',  // 🔧 使用 127.0.0.1 避免与 ComfyUI 的 CORS 问题
      port: 5173,  // L-Port 固定 5173
      strictPort: true,
      allowedHosts: ['.cpolar.top'],  // 允许 cpolar 内网穿透域名
      watch: {
        usePolling: true,  // /mnt/d 为 drvfs 挂载，inotify 不可靠，改轮询
        interval: 500,
      },
      proxy: apiProxy()
    },
    preview: {
      host: '127.0.0.1',
      port: 5173,  // L-Port 固定 5173
      strictPort: true,
      allowedHosts: ['.cpolar.top'],  // 允许 cpolar 内网穿透域名
      proxy: apiProxy()
    }
  }
})
