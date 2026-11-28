import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // Read VITE_* settings from the project-root .env, next to the back end's settings.
  envDir: '..',
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
