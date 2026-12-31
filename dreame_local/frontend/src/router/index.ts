import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

/** Die Pfade kennt auch der Server (`webui.py`). */
export const PAGES = [
  {
    path: '/',
    name: 'home',
    component: () => import('@/views/HomeView.vue'),
    meta: { title: 'nav.home', icon: 'dock', statePoll: 3000 },
  },
  {
    path: '/rooms',
    name: 'rooms',
    component: () => import('@/views/RoomsView.vue'),
    meta: { title: 'nav.rooms', icon: 'map', statePoll: 5000 },
  },
  {
    path: '/shortcuts',
    name: 'shortcuts',
    component: () => import('@/views/ShortcutsView.vue'),
    meta: { title: 'nav.shortcuts', icon: 'play', statePoll: 5000 },
  },
  {
    path: '/backups',
    name: 'backups',
    component: () => import('@/views/BackupsView.vue'),
    meta: { title: 'nav.backups', icon: 'copy', statePoll: 5000 },
  },
  {
    path: '/diagnostics',
    name: 'diagnostics',
    component: () => import('@/views/DiagnosticsView.vue'),
    meta: { title: 'nav.diagnostics', icon: 'info', statePoll: 3000 },
  },
] satisfies RouteRecordRaw[]

// Hinter HA-Ingress liegt die Oberfläche unter einem wechselnden Pfad. Alle Seiten liegen auf einer
// Ebene, der Ordner der geladenen Seite ist deshalb die Basis.
const base = new URL('.', document.baseURI).pathname

export const router = createRouter({
  history: createWebHistory(base),
  routes: [...PAGES, { path: '/:unknown(.*)*', redirect: '/' }],
  scrollBehavior: (_to, _from, savedPosition) => savedPosition ?? { top: 0 },
})
