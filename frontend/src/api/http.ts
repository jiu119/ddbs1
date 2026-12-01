import axios, { type AxiosRequestConfig } from 'axios'
import type { ApiEnvelope, ApiErrorBody } from '@/types/api'
export const TOKEN_KEY = 'ddbs_access_token'
export const http = axios.create({ baseURL: '/api/v1', timeout: 15000, headers: { 'Content-Type': 'application/json' } })
http.interceptors.request.use(config => { const token = sessionStorage.getItem(TOKEN_KEY); if (token) config.headers.Authorization = `Bearer ${token}`; return config })
http.interceptors.response.use(r => r, error => { if (error.response?.status === 401) { sessionStorage.removeItem(TOKEN_KEY); if (location.pathname !== '/login') location.href = '/login' }; return Promise.reject(error) })
export async function requestData<T>(config: AxiosRequestConfig): Promise<T> { const r = await http.request<ApiEnvelope<T>>(config); return r.data.data }
export const idempotencyHeaders = () => ({ 'Idempotency-Key': crypto.randomUUID() })
export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) { const body = error.response?.data as ApiErrorBody | undefined; const code = body?.error?.code; const msg = body?.error?.message; if (code || msg) return [code, msg].filter(Boolean).join('：'); if (!error.response) return '无法连接后端，请检查服务地址和后端是否启动'; if (error.code === 'ECONNABORTED') return '请求超时'; return `请求失败（HTTP ${error.response.status}）` }
  return error instanceof Error ? error.message : '未知错误'
}
