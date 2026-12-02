import { render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApprovalsPage } from '@/pages/ApprovalsPage'
import * as publishingApi from '@/services/publishingApi'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/jobGenerationApi', () => ({
  getJobDetailApi: vi.fn().mockResolvedValue({
    job: {
      id: 'j-1',
      company_id: 'c-1',
      title: 'Senior Backend Engineer',
      normalized_title: 'senior backend engineer',
      structured_data: {
        title: 'Senior Backend Engineer',
        summary: 'Build reliable APIs.',
        responsibilities: [],
        required_qualifications: [],
        preferred_qualifications: [],
        skills: ['Python'],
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
      status: 'PENDING_APPROVAL',
      current_version_number: 1,
      created_by: null,
      updated_by: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
    current_version: null,
    quality_evaluation: null,
  }),
}))

vi.mock('@/services/publishingApi', () => ({
  listApprovalsApi: vi.fn(),
  getApprovalHistoryApi: vi.fn().mockResolvedValue([]),
  approveApprovalApi: vi.fn(),
  rejectApprovalApi: vi.fn(),
  requestChangesApprovalApi: vi.fn(),
}))

describe('ApprovalsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.setState({
      user: {
        id: 'user-submitter',
        email: 'sub@example.com',
        full_name: 'Submitter',
        is_active: true,
        is_superuser: false,
        is_verified: true,
        created_at: new Date().toISOString(),
        last_login_at: null,
        roles: ['JOB_MANAGER'],
        permissions: ['jobs.approvals.read', 'jobs.approvals.approve'],
        company_ids: [],
      } as AuthUser,
    })
  })

  it('displays separation-of-duties warning and disables self-approval', async () => {
    vi.mocked(publishingApi.listApprovalsApi).mockResolvedValueOnce({
      items: [
        {
          id: 'app-1',
          job_id: 'j-1',
          job_version_id: 'ver-1',
          company_id: 'c-1',
          submitted_by: 'user-submitter',
          assigned_reviewer_id: null,
          reviewed_by: null,
          approval_status: 'PENDING_APPROVAL',
          submission_note: 'Ready',
          reviewer_comment: null,
          quality_score_snapshot: 88,
          validation_snapshot: { is_valid: true },
          submitted_at: new Date().toISOString(),
          reviewed_at: null,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
      total: 1,
      limit: 25,
      offset: 0,
    })

    render(<ApprovalsPage />)

    await waitFor(() => {
      expect(
        screen.getByText(/Separation of duties: You submitted this version/i),
      ).toBeInTheDocument()
    })

    expect(
      screen.getByRole('button', { name: 'Approve Version' }),
    ).toBeDisabled()
  })
})
