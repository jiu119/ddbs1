import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { getMeApi, loginApi } from '@/api/auth'
import { TOKEN_KEY } from '@/api/http'
import type { CampusId, UserContext } from '@/types/api'
export const useAuthStore = defineStore('auth', () => {
  const user = ref<UserContext | null>(null)
  const ready = ref(false)
  const isLoggedIn = computed(() => !!user.value)
  async function login(data: { home_campus_id: CampusId; username: string; password: string }) {
    const result = await loginApi(data)
    sessionStorage.setItem(TOKEN_KEY, result.access_token)
    user.value = result.user
    ready.value = true
  }
  async function restore() {
    if (ready.value) return
    const token = sessionStorage.getItem(TOKEN_KEY)
    if (!token) { ready.value = true; return }
    try { user.value = (await getMeApi()).user }
    catch { sessionStorage.removeItem(TOKEN_KEY); user.value = null }
    finally { ready.value = true }
  }
  function logout() { sessionStorage.removeItem(TOKEN_KEY); user.value = null; ready.value = true }
  function canAccessCampus(id: CampusId) { return !!user.value && (user.value.role === 'SYS_ADMIN' || user.value.campus_scope.includes(id)) }
  return { user, ready, isLoggedIn, login, restore, logout, canAccessCampus }
})
