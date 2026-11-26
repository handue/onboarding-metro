import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const BACKEND_PORT = parseInt(process.env.BACKEND_PORT ?? '8600', 10)
const FRONTEND_PORT = parseInt(process.env.FRONTEND_PORT ?? '5600', 10)

// https://vite.dev/config/
export default defineConfig({
  base: process.env.DEMO_BASE ?? '/',
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: FRONTEND_PORT,
    strictPort: true,
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${BACKEND_PORT}`,
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
  },
})
