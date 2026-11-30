import { requestData } from './http'
import type { LoginResult, UserContext } from '@/types/api'
export const loginApi = (data: { home_campus_id: string; username: string; password: string }) => requestData<LoginResult>({ method: 'POST', url: '/auth/login', data })
export const getMeApi = () => requestData<{ user: UserContext }>({ method: 'GET', url: '/auth/me' })
