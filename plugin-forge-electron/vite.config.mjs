import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  root: fileURLToPath(new URL('./renderer', import.meta.url)),
  base: './',
  plugins: [vue()],
  resolve: {
    // 动态插件 ui.js 的 template 字符串需要运行时编译器。
    alias: {
      vue: fileURLToPath(new URL('./node_modules/vue/dist/vue.esm-bundler.js', import.meta.url)),
    },
  },
  build: {
    outDir: fileURLToPath(new URL('./renderer_dist', import.meta.url)),
    emptyOutDir: true,
    cssCodeSplit: false,
    target: 'chrome120',
  },
})
