import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { purgeCss } from 'vite-plugin-tailwind-purgecss'
import { join } from 'path'

export default defineConfig({
  plugins: [
    vue(),
    purgeCss()
  ],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  },
  resolve: {
    alias: {
      '@': join(__dirname, './src')
    }
  },
  build: {
    outDir: '../machineuse/web',
    emptyOutDir: true
  }
})