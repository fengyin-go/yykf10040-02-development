import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import ShiftBoardView from '@/views/ShiftBoardView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/shift-board', name: 'shift-board', component: ShiftBoardView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
