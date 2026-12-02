import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { EmployerIntegrationsPage } from '@/pages/EmployerIntegrationsPage'
import * as indeedApi from '@/services/indeedApi'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/companyApi', () => ({
  fetchCompanies: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'c-1',
        legal_name: 'ALBACORE TECHNOLOGY LTD',
        registration_number: '01234567',
        country_code: 'GB',
        company_status: 'active',
        lifecycle_status: 'ONBOARDED',
        source_code: 'companies_house',
        source_name: 'UK Companies House',
        last_checked_at: null,
        created_at: new Date().toISOString(),
      },
    ],
    total: 1,
    page: 1,
    page_size: 50,
  }),
}))

vi.mock('@/services/indeedApi', () => ({
  fetchPartnerConfigApi: vi.fn().mockResolvedValue({
    id: 'p-1',
    integration_name: 'indeed_job_sync',
    environment: 'sandbox',
    partner_status: 'NOT_CONFIGURED',
    application_status: 'NOT_CONFIGURED',
    developer_agreement_status: 'NOT_REQUESTED',
    job_sync_service_status: 'NOT_REQUESTED',
    indeed_apply_status: 'NOT_REQUESTED',
    api_base_url: 'https://apis.indeed.com/graphql',
    enabled: false,
    production_publishing_enabled: false,
    last_health_check_at: null,
  }),
  runPartnerHealthCheckApi: vi.fn().mockResolvedValue({
    healthy: true,
    environment: 'sandbox',
    production_publishing_enabled: false,
  }),
  fetchEmployerMappingApi: vi.fn().mockResolvedValue(null),
  createEmployerMappingApi: vi.fn(),
  fetchSubscriptionApi: vi.fn().mockResolvedValue({
    id: 'sub-1',
    company_id: 'c-1',
    subscription_status: 'ACTIVE_PAID',
    source_system: 'MANUAL',
    verified_at: null,
  }),
  fetchCareerSiteApi: vi.fn().mockResolvedValue({
    id: 'cs-1',
    company_id: 'c-1',
    career_site_url: 'https://albacore.co.uk/careers',
    career_site_status: 'READY',
    ownership_verified: true,
    publicly_accessible: true,
    is_job_source_of_truth: true,
    validation_errors: [],
  }),
  fetchEligibilityApi: vi.fn().mockResolvedValue({
    id: 'ev-1',
    company_id: 'c-1',
    policy_version: '2026-12.v1',
    outcome: 'REQUIRES_REVIEW',
    failed_checks: [],
    warnings: ['indeed_job_sync_partner_not_yet_approved'],
    missing_requirements: [],
    evaluated_at: new Date().toISOString(),
  }),
  evaluateEligibilityApi: vi.fn(),
  fetchClientIntegrationApi: vi.fn().mockResolvedValue(null),
  requestClientIntegrationApi: vi.fn(),
  optOutClientApi: vi.fn(),
  fetchSyncEventsApi: vi.fn().mockResolvedValue([]),
  reconcileSyncApi: vi.fn(),
}))

const opsUser: AuthUser = {
  id: 'u-ops',
  email: 'ops@example.com',
  full_name: 'Ops Manager',
  is_active: true,
  is_verified: true,
  is_superuser: false,
  roles: ['OPERATIONS_MANAGER'],
  permissions: [
    'indeed.integration.read',
    'indeed.integration.manage',
    'indeed.employers.read',
    'indeed.employers.manage',
    'indeed.eligibility.read',
    'indeed.eligibility.evaluate',
    'indeed.clients.opt_out',
    'indeed.sync.read',
    'indeed.sync.reconcile',
  ],
  company_ids: [],
  created_at: new Date().toISOString(),
  last_login_at: null,
}

const viewerUser: AuthUser = {
  ...opsUser,
  id: 'u-viewer',
  roles: ['VIEWER'],
  permissions: ['indeed.integration.read', 'indeed.eligibility.read', 'indeed.sync.read'],
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <EmployerIntegrationsPage />
    </QueryClientProvider>,
  )
}

describe('EmployerIntegrationsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().setAuth(opsUser, 'tok-ops')
  })

  it('renders partner sandbox status, eligibility, and career site readiness', async () => {
    renderPage()
    expect(await screen.findByText(/DISABLED \(Phase 6 Gate\)/)).toBeInTheDocument()
    expect(await screen.findByText(/Outcome: REQUIRES_REVIEW/)).toBeInTheDocument()
    expect(await screen.findByText(/Career Site: READY/)).toBeInTheDocument()
  })

  it('runs partner health check', async () => {
    renderPage()
    fireEvent.click(screen.getByRole('button', { name: 'Partner Health Check' }))
    await waitFor(() => {
      expect(indeedApi.runPartnerHealthCheckApi).toHaveBeenCalled()
    })
    expect(await screen.findByText(/Health check: Healthy \(sandbox\)/)).toBeInTheDocument()
  })

  it('hides mutating actions for VIEWER role', async () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    renderPage()
    expect(await screen.findByText(/Outcome: REQUIRES_REVIEW/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Evaluate' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Opt Out' })).not.toBeInTheDocument()
  })
})
