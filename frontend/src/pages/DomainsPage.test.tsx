import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { DomainsPage } from '@/pages/DomainsPage'
import * as domainApi from '@/services/domainApi'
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
        lifecycle_status: 'AUTHORIZED',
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

vi.mock('@/services/domainApi', () => ({
  fetchDomainsApi: vi.fn().mockResolvedValue([
    {
      id: 'd-1',
      company_id: 'c-1',
      domain_name: 'albacore-tech.co.uk',
      normalized_domain_name: 'albacore-tech.co.uk',
      registrar_name: null,
      dns_provider: 'mock_dns',
      domain_status: 'PROVIDER_CONNECTED',
      ownership_verification_status: 'VERIFIED',
      management_status: 'MANAGED',
      last_dns_checked_at: null,
      created_at: new Date().toISOString(),
    },
  ]),
  createDomainApi: vi.fn().mockResolvedValue({ id: 'd-2', normalized_domain_name: 'new.co.uk' }),
  issueOwnershipChallengeApi: vi.fn().mockResolvedValue({
    id: 'ch-1',
    domain_id: 'd-1',
    verification_method: 'DNS_TXT',
    challenge_value: 'ajpe-verify=token123',
    verification_status: 'PENDING',
    expires_at: new Date().toISOString(),
    attempt_count: 0,
  }),
  checkOwnershipApi: vi.fn(),
  fetchProviderConnectionsApi: vi.fn().mockResolvedValue([]),
  connectDnsProviderApi: vi.fn(),
  syncDnsApi: vi.fn().mockResolvedValue({ records: [], warnings: [] }),
  fetchDnsRecordsApi: vi.fn().mockResolvedValue([
    {
      id: 'rec-1',
      domain_id: 'd-1',
      record_type: 'A',
      record_name: 'albacore-tech.co.uk',
      record_value: '93.184.216.34',
      priority: null,
      ttl: 3600,
      source: 'PROVIDER_SYNC',
      managed_by_platform: false,
      last_synced_at: new Date().toISOString(),
    },
  ]),
  fetchChangePlansApi: vi.fn().mockResolvedValue([
    {
      id: 'plan-1',
      domain_id: 'd-1',
      plan_reference: 'DNS-123456',
      purpose: 'Business email DNS setup',
      change_status: 'PENDING_APPROVAL',
      rollback_plan: {},
      failure_summary: null,
      items: [],
      created_at: new Date().toISOString(),
    },
  ]),
  approveChangePlanApi: vi.fn(),
  executeChangePlanApi: vi.fn(),
  rollbackChangePlanApi: vi.fn(),
  fetchEmailConfigsApi: vi.fn().mockResolvedValue([
    {
      id: 'em-1',
      domain_id: 'd-1',
      email_provider: 'mock_email',
      configuration_status: 'ACTIVE',
      mx_verified: true,
      spf_verified: true,
      dkim_verified: true,
      dmarc_verified: true,
      last_checked_at: null,
    },
  ]),
  configureEmailApi: vi.fn(),
  verifyEmailApi: vi.fn(),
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
    'domains.read',
    'domains.create',
    'domains.verify',
    'domains.connect_provider',
    'dns.records.read',
    'dns.change_plan.create',
    'dns.change_plan.approve',
    'dns.change_plan.execute',
    'dns.change_plan.rollback',
    'email.configuration.read',
    'email.configuration.manage',
  ],
  company_ids: [],
  created_at: new Date().toISOString(),
  last_login_at: null,
}

const viewerUser: AuthUser = {
  ...opsUser,
  id: 'u-viewer',
  roles: ['VIEWER'],
  permissions: ['domains.read', 'dns.records.read', 'email.configuration.read'],
}

function renderDomains() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <DomainsPage />
    </QueryClientProvider>,
  )
}

describe('DomainsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().setAuth(opsUser, 'tok-ops')
  })

  it('renders domain overview, DNS records, change plans, and email status', async () => {
    renderDomains()

    expect(await screen.findByText(/albacore-tech.co.uk · Status:/)).toBeInTheDocument()
    expect(await screen.findByText(/93.184.216.34/)).toBeInTheDocument()
    expect(await screen.findByText(/DNS-123456/)).toBeInTheDocument()
    expect(await screen.findByText(/mock_email · ACTIVE/)).toBeInTheDocument()
  })

  it('issues TXT challenge when clicked', async () => {
    renderDomains()
    const btn = await screen.findByRole('button', { name: 'Issue TXT Challenge' })
    fireEvent.click(btn)
    await waitFor(() => {
      expect(domainApi.issueOwnershipChallengeApi).toHaveBeenCalledWith('c-1', 'd-1')
    })
    expect(await screen.findByText('ajpe-verify=token123')).toBeInTheDocument()
  })

  it('hides mutating actions for VIEWER role', async () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    renderDomains()

    expect(await screen.findByText(/DNS-123456/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add Domain' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
  })
})
