import { fileURLToPath, URL } from 'node:url'
import VueI18nPlugin from '@intlify/unplugin-vue-i18n/vite'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

const path = (name: string) => fileURLToPath(new URL(name, import.meta.url))

export default defineConfig({
  // Relative Pfade: HA-Ingress stellt ein wechselndes Token voran.
  base: './',
  plugins: [
    vue(),
    // Übersetzt die Sprachdateien schon beim Bau, der Browser braucht keinen Message-Compiler.
    VueI18nPlugin({ include: path('./src/locales/**') }),
  ],
  resolve: { alias: { '@': path('./src') } },
  build: {
    outDir: path('../app/webui'),
    emptyOutDir: true,
    assetsDir: 'static',
  },
  server: {
    proxy: { '/api': process.env.DREAME_BACKEND ?? 'http://localhost:8099' },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.spec.ts'],
    setupFiles: ['tests/setup.ts'],
  },
})
