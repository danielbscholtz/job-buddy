/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server and the API both listen only on 127.0.0.1.
// /api calls are proxied to the FastAPI backend, so the browser sees one origin.
// JOB_BUDDY_PORT and JOB_BUDDY_API run a second copy, such as the demo, beside the real one.
const port = Number(process.env.JOB_BUDDY_PORT ?? 5173)
const api = process.env.JOB_BUDDY_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port,
    strictPort: true,
    proxy: {
      '/api': api,
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
  },
})
