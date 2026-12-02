import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { PublishingPage } from '@/pages/PublishingPage'
import * as publishingApi from '@/services/publishingApi'

vi.mock('@/services/jobGenerationApi', () => ({
  listJobsApi: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'j-1',
        company_id: 'c-1',
        title: 'Senior Backend Engineer',
        normalized_title: 'senior backend engineer',
        structured_data: {
          title: 'Senior Backend Engineer',
          summary: 'Build APIs.',
          responsibilities: [],
          required_qualifications: [],
          preferred_qualifications: [],
          skills: [],
          employment_type: 'FULL_TIME',
          workplace_type: 'HYBRID',
          location: 'London, UK',
          salary_min: null,
          salary_max: null,
          salary_currency: null,
          benefits: [],
          application_instructions: null,
          disclaimer: null,
          source_facts_used: [],
        },
        employment_type: 'FULL_TIME',
        work_arrangement: 'HYBRID',
        location: 'London, UK',
        status: 'APPROVED',
        current_version_number: 1,
        created_by: null,
        updated_by: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ],
    total: 1,
    limit: 50,
    offset: 0,
  }),
}))

vi.mock('@/services/publishingApi', () => ({
  listPublishingRequestsApi: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'req-unknown',
        job_id: 'j-1',
        job_version_id: 'ver-1',
        company_id: 'c-1',
        approval_id: 'app-1',
        requested_by: 'u-1',
        provider: 'mock',
        environment: 'mock',
        operation: 'PUBLISH',
        request_status: 'PUBLISH_STATUS_UNKNOWN',
        idempotency_key: 'idem-1',
        attempt_count: 1,
        provider_reference: null,
        sourced_posting_id: 'ajpe-job-j-1',
        mapping_version: '2026-12.v1',
        confirmed_by_user: true,
        error_code: 'unknown_outcome',
        error_message_safe: 'Outcome unknown',
        requested_at: new Date().toISOString(),
        completed_at: null,
      },
    ],
    total: 1,
  }),
  getJobPublishingStatusApi: vi.fn().mockResolvedValue({
    job_id: 'j-1',
    job_status: 'APPROVED',
    current_version_number: 1,
    latest_request: null,
    events: [],
  }),
  evaluatePublishingEligibilityApi: vi.fn().mockResolvedValue({
    id: 'eval-1',
    company_id: 'c-1',
    job_id: 'j-1',
    job_version_id: 'ver-1',
    outcome: 'ELIGIBLE',
    checks: {},
    failure_reasons: [],
    warnings: [],
    remediation_actions: [],
    evaluated_by: 'u-1',
    evaluated_at: new Date().toISOString(),
  }),
  createPublishingRequestApi: vi.fn(),
  reconcilePublishingRequestApi: vi.fn(),
  expireJobApi: vi.fn(),
}))

describe('PublishingPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('requires explicit confirmation dialog and renders reconcile button for unknown outcome', async () => {
    render(<PublishingPage />)

    await waitFor(() => {
      expect(
        screen.getByRole('button', { name: 'Reconcile Outcome' }),
      ).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Check Eligibility' }))
    await waitFor(() => {
      expect(screen.getByText('ELIGIBLE')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Request Publishing' }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(
      screen.getByText('Confirm Publishing Request'),
    ).toBeInTheDocument()
    expect(publishingApi.createPublishingRequestApi).not.toHaveBeenCalled()
  })
})
