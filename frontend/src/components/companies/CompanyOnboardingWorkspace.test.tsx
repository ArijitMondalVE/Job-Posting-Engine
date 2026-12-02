import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { CompanyOnboardingWorkspace } from '@/components/companies/CompanyOnboardingWorkspace'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'
import type { CompanyDetail } from '@/types/company'

vi.mock('@/services/onboardingApi', () => ({
  startVerificationApi: vi.fn(),
  fetchVerificationHistoryApi: vi.fn().mockResolvedValue([
    {
      id: 'v-1',
      company_id: 'c-1',
      verification_reference: 'VER-ABC123',
      verification_status: 'REQUIRES_REVIEW',
      verification_type: 'OFFICIAL_REGISTRY',
      registry_data_snapshot: {},
      verification_method: 'automated_registry_check',
      verification_notes: 'Manual review required',
      created_at: new Date().toISOString(),
    },
  ]),
  reviewVerificationApi: vi.fn(),
  fetchRepresentativesApi: vi.fn().mockResolvedValue([
    {
      id: 'rep-1',
      company_id: 'c-1',
      user_id: null,
      full_name: 'Jane Director',
      business_email: 'jane@albacore.co.uk',
      job_title: 'Director',
      phone_number: null,
      representative_type: 'DIRECTOR',
      identity_verification_status: 'VERIFIED',
      authority_verification_status: 'APPROVED',
      verification_notes: null,
      created_at: new Date().toISOString(),
    },
  ]),
  createRepresentativeApi: vi.fn(),
  reviewRepresentativeApi: vi.fn(),
  fetchDocumentsApi: vi.fn().mockResolvedValue([]),
  uploadDocumentApi: vi.fn(),
  reviewDocumentApi: vi.fn(),
  createDocumentAccessUrlApi: vi.fn(),
  fetchAuthorizationTemplateApi: vi.fn().mockResolvedValue({
    version: '2026-12.v1',
    legal_notice: 'Sample template - requires legal review',
    consent_text: 'I confirm authority and consent to selected scopes.',
    scopes: [
      {
        scope_code: 'COMPANY_DATA_PROCESSING',
        title: 'Company Data Processing',
        description: 'Process company registration details.',
      },
      {
        scope_code: 'JOB_PUBLICATION',
        title: 'Job Publication',
        description: 'Publish approved jobs.',
      },
    ],
  }),
  fetchAuthorizationsApi: vi.fn().mockResolvedValue([]),
  requestAuthorizationApi: vi.fn(),
  reviewAuthorizationApi: vi.fn(),
  revokeAuthorizationApi: vi.fn(),
  fetchConsentsApi: vi.fn().mockResolvedValue([]),
  withdrawConsentApi: vi.fn(),
  fetchOnboardingApi: vi.fn().mockResolvedValue({
    id: 'onb-1',
    company_id: 'c-1',
    onboarding_reference: 'ONB-123456',
    onboarding_status: 'IN_PROGRESS',
    checklist_json: {
      company_verified: true,
      representative_approved: true,
      documents_accepted: false,
      authorization_approved: false,
      consent_accepted: false,
    },
  }),
  completeOnboardingApi: vi.fn(),
  activateCompanyApi: vi.fn(),
  fetchCompanyAuditLogsApi: vi.fn().mockResolvedValue([]),
}))

const sampleCompany: CompanyDetail = {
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
  lifecycle_status: 'VERIFICATION_REQUIRES_REVIEW',
  last_checked_at: null,
  created_at: new Date().toISOString(),
  registered_address: '10 Finsbury Square',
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
  provenance_records: [],
}

const opsUser: AuthUser = {
  id: 'u-ops',
  email: 'ops@example.com',
  full_name: 'Ops Manager',
  is_active: true,
  is_verified: true,
  is_superuser: false,
  roles: ['OPERATIONS_MANAGER'],
  permissions: [
    'companies.verify',
    'companies.verification.read',
    'companies.verification.review',
    'companies.representatives.read',
    'companies.representatives.manage',
    'companies.documents.read',
    'companies.documents.upload',
    'companies.documents.review',
    'companies.authorization.read',
    'companies.authorization.request',
    'companies.authorization.review',
    'companies.authorization.revoke',
    'companies.consent.read',
    'companies.onboarding.read',
    'companies.onboarding.manage',
    'companies.activate',
  ],
  company_ids: [],
  created_at: new Date().toISOString(),
  last_login_at: null,
}

function renderWorkspace() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <CompanyOnboardingWorkspace company={sampleCompany} onClose={vi.fn()} />
    </QueryClientProvider>,
  )
}

describe('CompanyOnboardingWorkspace', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.getState().setAuth(opsUser, 'tok-ops')
  })

  it('displays verification status and manual review actions', async () => {
    renderWorkspace()
    fireEvent.click(screen.getByRole('button', { name: 'Verification' }))
    expect(await screen.findByText(/VER-ABC123/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Approve Verification' })).toBeInTheDocument()
  })

  it('does not preselect authorization scopes', async () => {
    renderWorkspace()
    fireEvent.click(screen.getByRole('button', { name: 'Authorization & Consent' }))
    const checkboxes = await screen.findAllByRole('checkbox')
    expect(checkboxes.length).toBeGreaterThan(0)
    checkboxes.forEach((cb) => expect(cb).not.toBeChecked())
  })

  it('displays onboarding checklist items', async () => {
    renderWorkspace()
    fireEvent.click(screen.getByRole('button', { name: 'Onboarding' }))
    expect(await screen.findByText(/ONB-123456/)).toBeInTheDocument()
    expect(screen.getByText(/company verified/i)).toBeInTheDocument()
    expect(screen.getByText(/documents accepted/i)).toBeInTheDocument()
  })
})
