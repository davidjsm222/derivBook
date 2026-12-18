import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  worker: { format: 'es' },
  // Pyodide is loaded from the CDN at runtime; the npm package is only for types and the bench
  optimizeDeps: { exclude: ['pyodide'] },
  // /api/market is a Vercel Python function (../api/market.py); `npm run dev:live`
  // serves it on API_PORT for local work
  server: { proxy: { '/api': `http://127.0.0.1:${process.env.API_PORT ?? '8790'}` } },
})
