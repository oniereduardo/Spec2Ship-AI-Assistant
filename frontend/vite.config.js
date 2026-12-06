import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo /api se redirige al backend local, así el mismo código funciona en :5173 y servido desde :8000.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${process.env.ORCH_PORT || 8000}`,
        changeOrigin: true,
      },
    },
  },
})
