import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  // MapLibre is most of the bundle and can't be split further.
  build: { chunkSizeWarningLimit: 1200 },
})
