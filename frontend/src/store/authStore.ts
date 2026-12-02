import { create } from 'zustand'

import type { AuthUser } from '@/types/auth'

interface AuthState {
  user: AuthUser | null
  accessToken: string | null
  isAuthenticated: boolean
  isInitializing: boolean
  setAuth: (user: AuthUser, accessToken: string) => void
  setUser: (user: AuthUser) => void
  clearAuth: () => void
  setInitializing: (initializing: boolean) => void
}

/**
 * In-memory authentication store.
 * Access tokens are intentionally kept in memory (never localStorage).
 */
export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  accessToken: null,
  isAuthenticated: false,
  isInitializing: true,
  setAuth: (user, accessToken) =>
    set({
      user,
      accessToken,
      isAuthenticated: true,
      isInitializing: false,
    }),
  setUser: (user) => set({ user }),
  clearAuth: () =>
    set({
      user: null,
      accessToken: null,
      isAuthenticated: false,
      isInitializing: false,
    }),
  setInitializing: (isInitializing) => set({ isInitializing }),
}))

export function hasRole(user: AuthUser | null, roles?: string[]): boolean {
  if (!user) return false
  if (user.is_superuser || user.roles.includes('SUPER_ADMIN')) return true
  if (!roles || roles.length === 0) return true
  return roles.some((role) => user.roles.includes(role))
}

export function hasPermission(user: AuthUser | null, permissions?: string[]): boolean {
  if (!user) return false
  if (user.is_superuser || user.roles.includes('SUPER_ADMIN')) return true
  if (!permissions || permissions.length === 0) return true
  return permissions.every((perm) => user.permissions.includes(perm))
}
