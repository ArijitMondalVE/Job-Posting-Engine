import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { ProtectedRoute } from '@/components/common/ProtectedRoute'
import { AppShell } from '@/components/layout/AppShell'
import { AIJobEditorPage } from '@/pages/AIJobEditorPage'
import { AnalyticsPage } from '@/pages/AnalyticsPage'
import { ApprovalsPage } from '@/pages/ApprovalsPage'
import { AutomationPage } from '@/pages/AutomationPage'
import { CompaniesPage } from '@/pages/CompaniesPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { DomainsPage } from '@/pages/DomainsPage'
import { EmployerIntegrationsPage } from '@/pages/EmployerIntegrationsPage'
import { ForgotPasswordPage } from '@/pages/ForgotPasswordPage'
import { JobManagementPage } from '@/pages/JobManagementPage'
import { JobModificationsPage } from '@/pages/JobModificationsPage'
import { LoginPage } from '@/pages/LoginPage'
import { ProfilePage } from '@/pages/ProfilePage'
import { PublishingPage } from '@/pages/PublishingPage'
import { RegisterPage } from '@/pages/RegisterPage'
import { ResetPasswordPage } from '@/pages/ResetPasswordPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { UnauthorizedPage } from '@/pages/UnauthorizedPage'
import { refreshSessionApi } from '@/services/api'
import { useAuthStore } from '@/store/authStore'

const queryClient = new QueryClient()

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />

      <Route
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route
          path="/companies"
          element={
            <ProtectedRoute requiredPermissions={['companies.read']}>
              <CompaniesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/domains"
          element={
            <ProtectedRoute requiredPermissions={['domains.read']}>
              <DomainsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/integrations"
          element={
            <ProtectedRoute requiredPermissions={['indeed.integration.read']}>
              <EmployerIntegrationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/jobs"
          element={
            <ProtectedRoute requiredPermissions={['jobs.read']}>
              <JobManagementPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/ai-editor"
          element={
            <ProtectedRoute requiredPermissions={['jobs.create']}>
              <AIJobEditorPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/modifications"
          element={
            <ProtectedRoute requiredPermissions={['jobs.modifications.read']}>
              <JobModificationsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/approvals"
          element={
            <ProtectedRoute requiredPermissions={['jobs.approvals.read']}>
              <ApprovalsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/publishing"
          element={
            <ProtectedRoute requiredPermissions={['jobs.publishing.read']}>
              <PublishingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/automation"
          element={
            <ProtectedRoute requiredRoles={['OPERATIONS_MANAGER']}>
              <AutomationPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/analytics"
          element={
            <ProtectedRoute requiredPermissions={['analytics.read']}>
              <AnalyticsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/settings"
          element={
            <ProtectedRoute requiredPermissions={['settings.manage']}>
              <SettingsPage />
            </ProtectedRoute>
          }
        />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/unauthorized" element={<UnauthorizedPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export function App() {
  useEffect(() => {
    refreshSessionApi().catch(() => {
      useAuthStore.getState().clearAuth()
    })
  }, [])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
