import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AppRoutes } from '@/App'
import * as api from '@/services/api'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/api', async () => {
  const actual = await vi.importActual<typeof import('@/services/api')>('@/services/api')
  return {
    ...actual,
    fetchHealth: vi.fn().mockResolvedValue({
      status: 'ok',
      service: 'automated-job-engine-api',
      version: '0.2.0',
      environment: 'test',
    }),
    loginApi: vi.fn(),
    logoutApi: vi.fn().mockResolvedValue(undefined),
    fetchSessionsApi: vi.fn().mockResolvedValue([]),
  }
})

const viewerUser: AuthUser = {
  id: 'u-1',
  email: 'viewer@example.com',
  full_name: 'Viewer User',
  is_active: true,
  is_verified: true,
  is_superuser: false,
  roles: ['VIEWER'],
  permissions: ['companies.read', 'jobs.read', 'analytics.read'],
  company_ids: [],
  created_at: new Date().toISOString(),
  last_login_at: null,
}

const adminUser: AuthUser = {
  ...viewerUser,
  id: 'u-2',
  email: 'admin@example.com',
  full_name: 'Super Admin',
  is_superuser: true,
  roles: ['SUPER_ADMIN'],
  permissions: ['settings.manage', 'companies.read', 'jobs.read', 'analytics.read'],
}

function renderRoutes(initialRoute = '/') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Authentication & RBAC UI', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().clearAuth()
  })

  it('redirects unauthenticated users to /login', () => {
    renderRoutes('/companies')
    expect(screen.getByRole('heading', { name: 'Sign In' })).toBeInTheDocument()
  })

  it('shows validation error on empty login submit', async () => {
    renderRoutes('/login')
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('valid email')
  })

  it('handles login success and failure states', async () => {
    vi.mocked(api.loginApi).mockRejectedValueOnce({
      response: { data: { detail: 'Invalid email or password' } },
    })

    renderRoutes('/login')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'viewer@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')

    vi.mocked(api.loginApi).mockResolvedValueOnce({
      access_token: 'tok-123',
      token_type: 'bearer',
      expires_in: 900,
      user: viewerUser,
    })

    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'Password123' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }))

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    })
  })

  it('shows loading state while restoring session', () => {
    useAuthStore.getState().setInitializing(true)
    renderRoutes('/')
    expect(screen.getByText('Restoring session...')).toBeInTheDocument()
  })

  it('enforces role-based navigation and unauthorized page for VIEWER', () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    renderRoutes('/settings')
    expect(screen.getByRole('heading', { name: 'Access Denied' })).toBeInTheDocument()
  })

  it('hides Settings from VIEWER sidebar and shows it for SUPER_ADMIN', () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    const { unmount } = renderRoutes('/')
    expect(screen.queryByRole('link', { name: 'Settings' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Companies' })).toBeInTheDocument()
    unmount()

    useAuthStore.getState().setAuth(adminUser, 'tok-admin')
    renderRoutes('/')
    expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
  })

  it('logs out and redirects to /login', async () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    renderRoutes('/')
    fireEvent.click(screen.getByRole('button', { name: 'Logout' }))
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Sign In' })).toBeInTheDocument()
    })
    expect(useAuthStore.getState().isAuthenticated).toBe(false)
  })
})
