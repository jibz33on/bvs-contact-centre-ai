import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const API_TARGET = process.env.VITE_API_TARGET ?? 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // In development, the browser calls /api/... and Vite forwards it unchanged to FastAPI,
    // which serves all routes under /api. Same paths in dev and production, no CORS setup.
    proxy: {
      '/api': { target: API_TARGET, changeOrigin: true },
    },
  },
})
