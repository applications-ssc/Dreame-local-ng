import { createPinia } from 'pinia'
import { createApp } from 'vue'
import '@/assets/base.css'
import App from './App.vue'
import { i18n } from './i18n'
import { router } from './router'

// Nach einem Update des Servers fehlen dem offenen Tab nachgeladene Dateien des alten Stands.
window.addEventListener('vite:preloadError', () => window.location.reload())

createApp(App).use(createPinia()).use(i18n).use(router).mount('#app')
