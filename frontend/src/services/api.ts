import axios from 'axios'

import { useAuthStore } from '@/store/authStore'
import type {
  AuthUser,
  ChangePasswordPayload,
  LoginPayload,
  RegisterPayload,
  ResetPasswordPayload,
  SessionInfo,
  TokenResponse,
} from '@/types/auth'
import type { DependencyHealthResponse, HealthResponse } from '@/types/health'

const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1'

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
  const prefix = `${name}=`
  const parts = document.cookie.split(';')
  for (const part of parts) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return null
}

const CSRF_STORAGE_KEY = 'job_engine_csrf_token'

function getStoredCsrfToken(): string | null {
  const fromCookie = readCookie('csrf_token')
  if (fromCookie) return fromCookie
  if (typeof sessionStorage !== 'undefined') {
    return sessionStorage.getItem(CSRF_STORAGE_KEY)
  }
  return null
}

function setStoredCsrfToken(token: string | null): void {
  if (typeof sessionStorage === 'undefined') return
  if (token) {
    sessionStorage.setItem(CSRF_STORAGE_KEY, token)
  } else {
    sessionStorage.removeItem(CSRF_STORAGE_KEY)
  }
}

export const apiClient = axios.create({
  baseURL: apiBaseUrl,
  timeout: 60000,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  const method = (config.method || 'get').toUpperCase()
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = getStoredCsrfToken()
    if (csrf) {
      config.headers['X-CSRF-Token'] = csrf
    }
  }
  return config
})

let refreshPromise: Promise<TokenResponse> | null = null

export async function refreshSessionApi(): Promise<TokenResponse> {
  if (!refreshPromise) {
    refreshPromise = apiClient
      .post<TokenResponse>('/auth/refresh', {})
      .then((res) => {
        useAuthStore.getState().setAuth(res.data.user, res.data.access_token)
        return res.data
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

apiClient.interceptors.response.use(
  (response) => {
    const csrfHeader = response.headers?.['x-csrf-token']
    if (typeof csrfHeader === 'string' && csrfHeader) {
      setStoredCsrfToken(csrfHeader)
    }
    return response
  },
  async (error) => {
    const originalRequest = error.config
    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !String(originalRequest.url || '').includes('/auth/login') &&
      !String(originalRequest.url || '').includes('/auth/refresh')
    ) {
      originalRequest._retry = true
      try {
        const refreshed = await refreshSessionApi()
        originalRequest.headers.Authorization = `Bearer ${refreshed.access_token}`
        return apiClient(originalRequest)
      } catch {
        useAuthStore.getState().clearAuth()
      }
    }
    return Promise.reject(error)
  },
)

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health')
  return data
}

export async function fetchDatabaseHealth(): Promise<DependencyHealthResponse> {
  const { data } = await apiClient.get<DependencyHealthResponse>('/health/database')
  return data
}

export async function fetchRedisHealth(): Promise<DependencyHealthResponse> {
  const { data } = await apiClient.get<DependencyHealthResponse>('/health/redis')
  return data
}

export async function loginApi(payload: LoginPayload): Promise<TokenResponse> {
  const { data } = await apiClient.post<TokenResponse>('/auth/login', payload)
  return data
}

export async function registerApi(payload: RegisterPayload): Promise<AuthUser> {
  const { data } = await apiClient.post<AuthUser>('/auth/register', payload)
  return data
}

export async function logoutApi(): Promise<void> {
  try {
    await apiClient.post('/auth/logout', {})
  } finally {
    setStoredCsrfToken(null)
  }
}

export async function fetchMeApi(): Promise<AuthUser> {
  const { data } = await apiClient.get<AuthUser>('/auth/me')
  return data
}

export async function fetchSessionsApi(): Promise<SessionInfo[]> {
  const { data } = await apiClient.get<SessionInfo[]>('/auth/sessions')
  return data
}

export async function changePasswordApi(payload: ChangePasswordPayload): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>('/auth/change-password', payload)
  return data
}

export async function forgotPasswordApi(email: string): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>('/auth/forgot-password', { email })
  return data
}

export async function resetPasswordApi(payload: ResetPasswordPayload): Promise<{ message: string }> {
  const { data } = await apiClient.post<{ message: string }>('/auth/reset-password', payload)
  return data
}

export interface RbacRole {
  id: string
  name: string
  description: string
}

export async function fetchRbacRolesApi(): Promise<RbacRole[]> {
  const { data } = await apiClient.get<RbacRole[]>('/rbac/roles')
  return data
}

export async function fetchRbacUsersApi(): Promise<AuthUser[]> {
  const { data } = await apiClient.get<AuthUser[]>('/rbac/users')
  return data
}

export async function assignUserRoleApi(userId: string, roleName: string): Promise<AuthUser> {
  const { data } = await apiClient.post<AuthUser>(`/rbac/users/${userId}/roles`, {
    role_name: roleName,
  })
  return data
}

export async function removeUserRoleApi(userId: string, roleName: string): Promise<AuthUser> {
  const { data } = await apiClient.delete<AuthUser>(
    `/rbac/users/${userId}/roles/${encodeURIComponent(roleName)}`,
  )
  return data
}
