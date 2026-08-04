import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// /api 代理到本地 FastAPI sidecar（端口 8000），开发时前后端分离联调
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
