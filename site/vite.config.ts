import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// base is relative so the build works on GitHub Pages under /<repo>/ without config.
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: { manualChunks: (id) => (id.includes('echarts') || id.includes('zrender') ? 'charts' : undefined) },
    },
  },
})
