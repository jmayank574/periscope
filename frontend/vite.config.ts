import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/periods': 'http://127.0.0.1:8000',
      '/agencies': 'http://127.0.0.1:8000',
      '/flags': 'http://127.0.0.1:8000',
      '/metrics': 'http://127.0.0.1:8000',
      '/intake': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
})
