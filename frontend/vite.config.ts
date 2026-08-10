import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// /api 代理到本地 FastAPI sidecar（端口 8000），开发时前后端分离联调
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // 关闭 emptyOutDir：构建产物目录清理会触发运行环境的 safe-delete 拦截（trash 操作），
  // 导致 vite build 在 emptyDir 阶段失败。vite 默认按内容哈希命名资源，旧文件不会被引用，故关闭无害。
  build: { emptyOutDir: false },
  server: {
    port: 5175,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8087',
        changeOrigin: true,
      },
    },
  },
})
