
import axios, { type AxiosRequestConfig, type Method } from 'axios'
import type { ApiEnvelope, ApiErrorBody } from '@/types/api'

export const TOKEN_KEY = 'ddbs_access_token'

export const http = axios.create({
  baseURL: '/api/v1',
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json'
  }
})

// 从当前标签页独立的 Session Storage 中读取令牌
http.interceptors.request.use(config => {
  const token = sessionStorage.getItem(TOKEN_KEY)

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  } else {
    delete config.headers.Authorization
  }

  return config
})

// 处理接口响应
http.interceptors.response.use(
  response => response,
  error => {
    if (
      error.response?.status === 401 &&
      !String(error.config?.url || '').includes('/auth/login')
    ) {
      const body = error.response.data as ApiErrorBody | undefined
      const code = body?.error?.code

      if (code !== 'INVALID_CURRENT_PASSWORD') {
        // 只清除当前标签页的登录令牌
        sessionStorage.removeItem(TOKEN_KEY)

        if (location.pathname !== '/login') {
          location.href = '/login'
        }
      }
    }

    return Promise.reject(error)
  }
)

export async function requestData<T>(
  config: AxiosRequestConfig
): Promise<T> {
  const response = await http.request<ApiEnvelope<T>>(config)
  return response.data.data
}

export const idempotencyHeaders = () => ({
  'Idempotency-Key': crypto.randomUUID()
})

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data as ApiErrorBody | undefined
    const code = body?.error?.code
    const message = body?.error?.message

    if (message) return message
    if (code === 'VERSION_CONFLICT') {
      return '资料已被其他操作更新，请刷新后重试。'
    }
    if (code === 'FORBIDDEN') {
      return '当前账户没有办理此项业务的权限。'
    }
    if (code === 'DB_UNAVAILABLE') {
      return '系统暂时无法完成操作，请稍后重试。'
    }
    if (!error.response) {
      return '暂时无法连接，请检查服务是否正常运行。'
    }
    if (error.code === 'ECONNABORTED') {
      return '请求超时，请稍后重试。'
    }

    return `操作未完成（${error.response.status}）`
  }

  return error instanceof Error
    ? error.message
    : '操作未完成，请稍后重试。'
}

export function api<T>(
  method: Method,
  url: string,
  data?: unknown,
  params?: Record<string, unknown>,
  idempotent = false
) {
  return requestData<T>({
    method,
    url,
    data,
    params,
    headers: idempotent ? idempotencyHeaders() : undefined
  })
}
