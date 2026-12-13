import axios, { AxiosError } from 'axios'

export const api = axios.create({ baseURL: '/api/v1', withCredentials: true, timeout: 180_000 })

export function readCookie(name: string): string | null {
  const m = document.cookie.match(new RegExp('(?:^|; )' + name.replace(/[.$?*|{}()[\]\\/+^]/g, '\\$&') + '=([^;]*)'))
  return m ? decodeURIComponent(m[1]) : null
}

// Double-submit CSRF token for state-changing admin requests (SRS FR-AUTH-03).
api.interceptors.request.use((cfg) => {
  const method = (cfg.method || 'get').toUpperCase()
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const t = readCookie('sbl_csrf')
    if (t) cfg.headers.set('X-CSRF-Token', t)
  }
  return cfg
})

let refreshing: Promise<unknown> | null = null
api.interceptors.response.use(undefined, async (error: AxiosError) => {
  const cfg = error.config as (typeof error.config & { _retried?: boolean }) | undefined
  const url = cfg?.url || ''
  if (error.response?.status === 401 && cfg && !cfg._retried && !url.startsWith('/auth/') && !url.startsWith('/chat')) {
    cfg._retried = true
    refreshing = refreshing || api.post('/auth/refresh').finally(() => { refreshing = null })
    try { await refreshing; return api(cfg) } catch { /* fall through */ }
  }
  return Promise.reject(error)
})

export interface ApiErrorBody { error?: { code: string; message: string; request_id?: string; details?: unknown } }

export function errorMessage(e: unknown, fallback = 'Something went wrong. Please try again.'): string {
  const ax = e as AxiosError<ApiErrorBody>
  return ax?.response?.data?.error?.message || fallback
}

export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
