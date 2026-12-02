import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { hasPermission, hasRole, useAuthStore } from '@/store/authStore'

interface ProtectedRouteProps {
  children: ReactNode
  requiredRoles?: string[]
  requiredPermissions?: string[]
}

export function ProtectedRoute({
  children,
  requiredRoles,
  requiredPermissions,
}: ProtectedRouteProps) {
  const { isAuthenticated, isInitializing, user } = useAuthStore()
  const location = useLocation()

  if (isInitializing) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        Restoring session...
      </div>
    )
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (!hasRole(user, requiredRoles) || !hasPermission(user, requiredPermissions)) {
    return <Navigate to="/unauthorized" replace />
  }

  return <>{children}</>
}
