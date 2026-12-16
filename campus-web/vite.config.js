import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// 开发阶段：Vue 5173 → Java 8094（/api 代理）
// 生产阶段：dist/ 由 Java 直接托管，同源访问，无跨域
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  server: {
    port: 5173,
    // 与后端自带页面和演示页共享一个文本渲染器。
    fs: { allow: [
      fileURLToPath(new URL('.', import.meta.url)),
      fileURLToPath(new URL('../backend/ui/assets/typewriter.js', import.meta.url))
    ] },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8094',
        changeOrigin: true
      }
    }
  },
  build: {
    outDir: 'dist',
    rollupOptions: {
      output: {
        manualChunks(id) {
          // 页面改动不再让浏览器重新下载通用依赖，PDF 仍按需加载。
          if (id.includes('/node_modules/') && !id.includes('/pdfjs-dist/')) return 'vendor'
        }
      }
    },
    chunkSizeWarningLimit: 1500
  }
})
