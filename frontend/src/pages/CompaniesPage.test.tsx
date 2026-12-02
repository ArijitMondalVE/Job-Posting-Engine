import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { CompaniesPage } from '@/pages/CompaniesPage'
import * as companyApi from '@/services/companyApi'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/companyApi', () => ({
  fetchRegistrySources: vi.fn().mockResolvedValue([
    {
      id: 'src-1',
      code: 'companies_house',
      name: 'UK Companies House',
      country_code: 'GB',
      source_type: 'government_api',
      base_url: 'https://api.company-information.service.gov.uk',
      documentation_url: 'https://developer.company-information.service.gov.uk/',
      is_active: true,
      requires_api_key: true,
    },
  ]),
  fetchCompanyOverview: vi.fn().mockResolvedValue({
    total_companies: 1,
    active_companies: 1,
    inactive_companies: 0,
    by_country: [{ country_code: 'GB', count: 1 }],
    running_discovery_jobs: 0,
    recent_discoveries: [],
  }),
  fetchCompanies: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'c-1',
        legal_name: 'ALBACORE TECHNOLOGY LTD',
        trading_name: null,
        registration_number: '01234567',
        country_code: 'GB',
        company_status: 'active',
        company_type: 'ltd',
        incorporation_date: '2018-04-12',
        source_code: 'companies_house',
        source_name: 'UK Companies House',
        last_checked_at: new Date().toISOString(),
        created_at: new Date().toISOString(),
      },
    ],
    total: 1,
    page: 1,
    page_size: 10,
  }),
  fetchCompanyDetail: vi.fn().mockResolvedValue({
    id: 'c-1',
    legal_name: 'ALBACORE TECHNOLOGY LTD',
    trading_name: null,
    registration_number: '01234567',
    country_code: 'GB',
    company_status: 'active',
    company_type: 'ltd',
    incorporation_date: '2018-04-12',
    source_code: 'companies_house',
    source_name: 'UK Companies House',
    last_checked_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
    registered_address: '10 Finsbury Square, London, EC2A 1AF',
    postal_code: 'EC2A 1AF',
    city: 'London',
    region: null,
    country: 'United Kingdom',
    dissolution_date: null,
    industry_code: '62020',
    industry_description: null,
    website: null,
    source_reference: '/company/01234567',
    registry_last_updated_at: null,
    identifiers: [],
    provenance_records: [
      {
        id: 'p-1',
        source_reference: '/company/01234567',
        retrieved_at: new Date().toISOString(),
        source_updated_at: null,
        source_payload_hash: 'abc123',
      },
    ],
  }),
  discoverCompanies: vi.fn().mockResolvedValue({
    id: 'job-1',
    requested_by_user_id: 'u-1',
    registry_source_id: 'src-1',
    registry_source_code: 'companies_house',
    search_query: 'ALBACORE',
    country_code: 'GB',
    status: 'COMPLETED',
    total_results: 1,
    imported_count: 1,
    updated_count: 0,
    skipped_count: 0,
    failed_count: 0,
    error_summary: null,
    started_at: new Date().toISOString(),
    completed_at: new Date().toISOString(),
    created_at: new Date().toISOString(),
  }),
  refreshCompany: vi.fn(),
  fetchDiscoveryJobs: vi.fn().mockResolvedValue([]),
  exportCompaniesCsv: vi.fn(),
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
    'companies.read',
    'companies.discover',
    'companies.refresh',
    'companies.export',
    'registry_sources.read',
  ],
  company_ids: [],
  created_at: new Date().toISOString(),
  last_login_at: null,
}

const viewerUser: AuthUser = {
  ...opsUser,
  id: 'u-viewer',
  roles: ['VIEWER'],
  permissions: ['companies.read'],
}

function renderCompanies() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <CompaniesPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('CompaniesPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().setAuth(opsUser, 'tok-ops')
  })

  it('renders overview, search form, results table, and detail view', async () => {
    renderCompanies()

    expect(await screen.findByText('ALBACORE TECHNOLOGY LTD')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Export CSV/i })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'View ALBACORE TECHNOLOGY LTD' }))
    expect(await screen.findByText(/10 Finsbury Square/)).toBeInTheDocument()
  })

  it('submits discovery search and shows discovery history', async () => {
    renderCompanies()
    const input = screen.getByLabelText('Company name or registration number')
    fireEvent.change(input, { target: { value: 'ALBACORE' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    await waitFor(() => {
      expect(companyApi.discoverCompanies).toHaveBeenCalledWith(
        {
          country_code: 'GB',
          registry_source: 'companies_house',
          search_query: 'ALBACORE',
        },
        expect.anything(),
      )
    })
  })

  it('hides export and refresh actions for VIEWER role', async () => {
    useAuthStore.getState().setAuth(viewerUser, 'tok-viewer')
    renderCompanies()

    expect(await screen.findByText('ALBACORE TECHNOLOGY LTD')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Export CSV/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Refresh ALBACORE TECHNOLOGY LTD' })).not.toBeInTheDocument()
  })

  it('renders empty state when no companies are returned', async () => {
    vi.mocked(companyApi.fetchCompanies).mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
    })
    renderCompanies()
    expect(
      await screen.findByText('No discovered companies match the current filters.'),
    ).toBeInTheDocument()
  })
})
