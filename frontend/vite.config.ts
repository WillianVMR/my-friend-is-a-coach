/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { mockBackend } from './mock/backend.ts'

// In development the dev server forwards API calls to the backend, so the
// browser sees one origin, as it does in production where the API serves the
// built frontend (spec 5.6, decision D21). No CORS setup anywhere.
const backend = process.env.BACKEND_URL ?? 'http://localhost:8000'

export default defineConfig(({ mode }) => {
  // `pnpm dev:mock`: no backend at all. A stand-in answers with invented
  // training, so the screens can be looked at without anybody's real data.
  const mock = mode === 'mock'
  return {
    plugins: [react(), ...(mock ? [mockBackend()] : [])],
    // The notices of the libraries built in, which their licences ask to go
    // with every copy: the minified files carry none. Served beside them.
    build: { license: { fileName: 'licenses.md' } },
    server: {
      proxy: mock
        ? undefined
        : {
            '/api': backend,
            '/health': backend,
          },
    },
    test: {
      environment: 'jsdom',
      setupFiles: './src/test/setup.ts',
      unstubGlobals: true,
      // Times of day are written in the viewer's zone. The tests have one zone.
      env: { TZ: 'UTC' },
    },
  }
})
