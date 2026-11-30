import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types/api'
import LoginView from '@/views/LoginView.vue'
import Layout from '@/layouts/AppLayout.vue'
import WorkspaceView from '@/views/WorkspaceView.vue'
import AccountView from '@/views/AccountView.vue'
declare module 'vue-router' { interface RouteMeta { requiresAuth?: boolean; roles?: UserRole[] } }
const all: UserRole[] = ['READER','LIBRARIAN','SYS_ADMIN']
const librarian: UserRole[] = ['LIBRARIAN']
const admin: UserRole[] = ['SYS_ADMIN']
const reader: UserRole[] = ['READER']
const mixed: UserRole[] = ['READER','LIBRARIAN']
const router = createRouter({ history: createWebHistory(), routes: [
  { path: '/login', name: 'login', component: LoginView },
  { path: '/', component: Layout, meta: { requiresAuth: true }, children: [
    { path: '', redirect: '/books' },
    { path: 'books', name: 'books', component: WorkspaceView, meta: { roles: all } },
    { path: 'cross-campus', name: 'cross-campus', component: WorkspaceView, meta: { roles: all } },
    { path: 'inventory', name: 'inventory', component: WorkspaceView, meta: { roles: librarian } },
    { path: 'loans', name: 'loans', component: WorkspaceView, meta: { roles: mixed } },
    { path: 'reservations', name: 'reservations', component: WorkspaceView, meta: { roles: all } },
    { path: 'transfers', name: 'transfers', component: WorkspaceView, meta: { roles: librarian } },
    { path: 'readers', name: 'readers', component: WorkspaceView, meta: { roles: admin } },
    { path: 'campuses', name: 'campuses', component: WorkspaceView, meta: { roles: admin } },
    { path: 'stats', name: 'stats', component: WorkspaceView, meta: { roles: [...librarian, ...admin] } },
    { path: 'hot-ranks', name: 'hot-ranks', component: WorkspaceView, meta: { roles: all } },
    { path: 'system', name: 'system', component: WorkspaceView, meta: { roles: admin } },
    { path: 'account', name: 'account', component: AccountView, meta: { roles: all } }
  ] },
  { path: '/:pathMatch(.*)*', redirect: '/' }
] })
router.beforeEach(async to => {
  const auth = useAuthStore()
  await auth.restore()
  if (to.meta.requiresAuth && !auth.isLoggedIn) return '/login'
  if (to.name === 'login' && auth.isLoggedIn) return '/books'
  if (to.meta.roles && auth.user && !to.meta.roles.includes(auth.user.role)) return '/books'
  return true
})
export default router
