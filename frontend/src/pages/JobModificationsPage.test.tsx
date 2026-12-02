import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { JobModificationsPage } from '@/pages/JobModificationsPage'
import * as jobModApi from '@/services/jobModificationApi'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/jobGenerationApi', () => ({
  listJobsApi: vi.fn().mockResolvedValue({
    items: [
      {
        id: 'j-1',
        company_id: 'c-1',
        title: 'Backend Engineer',
        normalized_title: 'backend engineer',
        structured_data: {
          title: 'Backend Engineer',
          summary: 'Build APIs.',
          responsibilities: ['Design APIs'],
          required_qualifications: ['Python'],
          preferred_qualifications: [],
          skills: ['Python'],
          employment_type: 'FULL_TIME',
          workplace_type: 'ONSITE',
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
        work_arrangement: 'ONSITE',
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

vi.mock('@/services/jobModificationApi', () => ({
  listJobModificationsApi: vi.fn().mockResolvedValue([]),
  listRemoteEligibilityApi: vi.fn().mockResolvedValue([]),
  evaluateRemoteEligibilityApi: vi.fn().mockResolvedValue({
    id: 'eval-1',
    company_id: 'c-1',
    job_id: 'j-1',
    source_version_id: 'v-1',
    target_work_arrangement: 'REMOTE',
    result: 'INSUFFICIENT_INFORMATION',
    criteria_results: {},
    evidence_references: [],
    missing_information: ['company_remote_hybrid_policy_unconfirmed'],
    warnings: [],
    blocking_reasons: [],
    evaluator_version: '2026-12.v1',
    evaluated_by: 'u-1',
    created_at: new Date().toISOString(),
  }),
  createModificationProposalApi: vi.fn().mockResolvedValue({
    proposal: {
      id: 'p-1',
      company_id: 'c-1',
      job_id: 'j-1',
      source_version_id: 'v-1',
      accepted_version_id: null,
      proposal_type: 'ONSITE_TO_HYBRID',
      status: 'NEEDS_REVIEW',
      original_work_arrangement: 'ONSITE',
      proposed_work_arrangement: 'HYBRID',
      requested_changes: {},
      proposed_changes: {
        comparison: {
          original_title: 'Backend Engineer',
          modified_title: 'Backend Engineer',
          original_work_arrangement: 'ONSITE',
          modified_work_arrangement: 'HYBRID',
          original_description: 'Old',
          modified_description: 'New',
        },
        material_change_summary: {
          is_material: true,
          categories: ['WORK_ARRANGEMENT'],
        },
      },
      provenance_data: {},
      validation_result: { is_valid: true },
      quality_score: 85,
      ai_provider: 'mock',
      ai_model: 'mock-v1',
      idempotency_key: 'k-1',
      created_by: 'u-1',
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
    },
    idempotent_replay: false,
  }),
  acceptModificationProposalApi: vi.fn(),
  rejectModificationProposalApi: vi.fn(),
}))

describe('JobModificationsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.setState({
      user: {
        id: 'u-1',
        email: 'mgr@example.com',
        full_name: 'Manager',
        is_active: true,
        is_superuser: false,
        is_verified: true,
        created_at: new Date().toISOString(),
        last_login_at: null,
        roles: ['JOB_MANAGER'],
        permissions: [
          'jobs.modifications.read',
          'jobs.modifications.create',
          'jobs.modifications.accept',
          'jobs.modifications.reject',
        ],
        company_ids: [],
      } as AuthUser,
    })
  })

  it('evaluates remote eligibility and generates a modification proposal', async () => {
    render(<JobModificationsPage />)

    await waitFor(() => {
      expect(screen.getByLabelText('Select Existing Job')).toHaveValue('j-1')
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Evaluate Remote Eligibility' }),
    )
    await waitFor(() => {
      expect(screen.getByText('INSUFFICIENT_INFORMATION')).toBeInTheDocument()
    })

    fireEvent.click(
      screen.getByRole('button', { name: 'Generate Modification Proposal' }),
    )
    await waitFor(() => {
      expect(jobModApi.createModificationProposalApi).toHaveBeenCalledTimes(1)
    })
  })
})
