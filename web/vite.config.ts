import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// The API runs on :8000 (uvicorn api.main:app --port 8000); the web app only talks to /api and /ws.
const API = 'http://localhost:8000'

export default defineConfig({
  plugins: [
    react(),
    // Installable app (feature 15, techContext.md -> PWA). The service worker keeps the app shell offline;
    // the last picture comes from localStorage (src/api/session.ts). API calls are never cached by it.
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'COP-ilot',
        short_name: 'COP-ilot',
        description: 'Shared picture for the crisis room: what changed, who needs to know, what to do now.',
        theme_color: '#0E1116',
        background_color: '#0E1116',
        display: 'standalone',
        start_url: '/',
        icons: [
          { src: '/pwa-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/pwa-512.png', sizes: '512x512', type: 'image/png', purpose: 'any maskable' },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,png,woff,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api/, /^\/ws/],
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024, // MapLibre makes the main bundle ~1.4 MB
      },
      devOptions: { enabled: false },
    }),
  ],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: API, changeOrigin: true },
      '/ws': { target: API.replace('http', 'ws'), ws: true },
    },
  },
})
