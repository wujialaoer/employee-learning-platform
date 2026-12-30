import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  build: {
    chunkSizeWarningLimit: 950,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (/node_modules\/(vue|@vue|vue-router|pinia)\//.test(id)) {
            return 'vendor-vue'
          }
          if (id.includes('/node_modules/axios/')) {
            return 'vendor-axios'
          }
          if (id.includes('/node_modules/@element-plus/icons-vue/')) {
            return 'vendor-el-icons'
          }
          if (
            id.includes('/node_modules/element-plus/') ||
            id.includes('/node_modules/@element-plus/') ||
            id.includes('/node_modules/lodash-es/') ||
            id.includes('/node_modules/dayjs/') ||
            id.includes('/node_modules/@floating-ui/') ||
            id.includes('/node_modules/async-validator/') ||
            id.includes('/node_modules/@vueuse/')
          ) {
            return 'vendor-element-plus'
          }
          return undefined
        },
      },
    },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/unit/**/*.spec.ts'],
  },
})
