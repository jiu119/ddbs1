import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import type { UserRole } from '@/types/api'
import LoginView from '@/views/LoginView.vue'
import Layout from '@/layouts/AppLayout.vue'
import BooksView from '@/views/BooksView.vue'
import CrossCampusView from '@/views/CrossCampusView.vue'
import InventoryView from '@/views/InventoryView.vue'
import BorrowView from '@/views/BorrowView.vue'
import ReturnView from '@/views/ReturnView.vue'
declare module 'vue-router' { interface RouteMeta { requiresAuth?: boolean; roles?: UserRole[] } }
const router = createRouter({ history: createWebHistory(), routes: [
 { path: '/login', name: 'login', component: LoginView }, { path: '/', component: Layout, meta: { requiresAuth: true }, children: [
  { path: '', redirect: '/books' }, { path: 'books', name: 'books', component: BooksView }, { path: 'cross-campus', name: 'cross-campus', component: CrossCampusView },
  { path: 'inventory', name: 'inventory', component: InventoryView, meta: { roles: ['LIBRARIAN'] } }, { path: 'borrow', name: 'borrow', component: BorrowView, meta: { roles: ['READER','LIBRARIAN'] } }, { path: 'return', name: 'return', component: ReturnView, meta: { roles: ['READER','LIBRARIAN'] } }
 ] }, { path: '/:pathMatch(.*)*', redirect: '/books' }
] })
router.beforeEach(async to => { const auth = useAuthStore(); await auth.restore(); if (to.meta.requiresAuth && !auth.isLoggedIn) return '/login'; if (to.name === 'login' && auth.isLoggedIn) return '/books'; if (to.meta.roles && auth.user && !to.meta.roles.includes(auth.user.role)) return '/books'; return true })
export default router
