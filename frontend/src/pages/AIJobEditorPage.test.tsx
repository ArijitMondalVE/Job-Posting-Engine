import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AIJobEditorPage } from '@/pages/AIJobEditorPage'
import * as jobGenApi from '@/services/jobGenerationApi'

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

vi.mock('@/services/jobGenerationApi', () => ({
  generateJobApi: vi.fn(),
  getJobDetailApi: vi.fn(),
  listJobVersionsApi: vi.fn().mockResolvedValue([
    {
      id: 'v-1',
      job_id: 'j-1',
      version_number: 1,
      structured_output: {
        title: 'Senior Backend Engineer',
        summary: 'Build backend services.',
        responsibilities: ['Design APIs', 'Write tests', 'Maintain DB'],
        required_qualifications: ['Python', 'PostgreSQL'],
        preferred_qualifications: [],
        skills: ['Python', 'PostgreSQL'],
        employment_type: 'FULL_TIME',
        workplace_type: 'HYBRID',
        location: 'London, UK',
        salary_min: null,
        salary_max: null,
        salary_currency: null,
        benefits: [],
        application_instructions: null,
        disclaimer: null,
        source_facts_used: ['company_name:ALBACORE TECHNOLOGY LTD'],
      },
      provenance_metadata: {},
      provider_metadata: { provider: 'mock' },
      prompt_version: '2026-12.v1',
      validation_result: {
        is_valid: true,
        status_recommendation: 'VALIDATED',
        errors: [],
        warnings: [],
        provenance_checks: {},
      },
      quality_score: 86,
      created_by: null,
      created_at: new Date().toISOString(),
    },
  ]),
  updateJobManuallyApi: vi.fn(),
  regenerateJobApi: vi.fn(),
  validateJobApi: vi.fn(),
}))

describe('AIJobEditorPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('generates an AI job draft and renders quality score without Indeed publish action', async () => {
    vi.mocked(jobGenApi.generateJobApi).mockResolvedValueOnce({
      job: {
        id: 'j-1',
        company_id: 'c-1',
        title: 'Senior Backend Engineer',
        normalized_title: 'senior backend engineer',
        structured_data: {
          title: 'Senior Backend Engineer',
          summary: 'Build backend services at ALBACORE TECHNOLOGY LTD.',
          responsibilities: ['Design APIs', 'Write tests', 'Maintain DB'],
          required_qualifications: ['Python', 'PostgreSQL'],
          preferred_qualifications: [],
          skills: ['Python', 'PostgreSQL'],
          employment_type: 'FULL_TIME',
          workplace_type: 'HYBRID',
          location: 'London, UK',
          salary_min: null,
          salary_max: null,
          salary_currency: null,
          benefits: [],
          application_instructions: null,
          disclaimer: null,
          source_facts_used: ['company_name:ALBACORE TECHNOLOGY LTD'],
        },
        employment_type: 'FULL_TIME',
        work_arrangement: 'HYBRID',
        location: 'London, UK',
        status: 'GENERATED',
        current_version_number: 1,
        created_by: null,
        updated_by: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      generation_request: {
        id: 'r-1',
        company_id: 'c-1',
        job_id: 'j-1',
        requested_by: null,
        provider: 'mock',
        model: 'mock-job-writer-v1',
        request_status: 'COMPLETED',
        idempotency_key: 'k-1',
        error_details: null,
        created_at: new Date().toISOString(),
        completed_at: new Date().toISOString(),
      },
      version: {
        id: 'v-1',
        job_id: 'j-1',
        version_number: 1,
        structured_output: {
          title: 'Senior Backend Engineer',
          summary: 'Build backend services.',
          responsibilities: ['Design APIs', 'Write tests', 'Maintain DB'],
          required_qualifications: ['Python', 'PostgreSQL'],
          preferred_qualifications: [],
          skills: ['Python', 'PostgreSQL'],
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
        provenance_metadata: {},
        provider_metadata: { provider: 'mock' },
        prompt_version: '2026-12.v1',
        validation_result: {
          is_valid: true,
          status_recommendation: 'VALIDATED',
          errors: [],
          warnings: [],
          provenance_checks: {},
        },
        quality_score: 86,
        created_by: null,
        created_at: new Date().toISOString(),
      },
      quality_evaluation: {
        id: 'q-1',
        job_version_id: 'v-1',
        overall_score: 86,
        criterion_scores: { clarity: 18, completeness: 18 },
        warnings: [],
        improvement_suggestions: [],
        evaluated_at: new Date().toISOString(),
      },
      duplicate_warnings: [],
      idempotent_replay: false,
    })

    render(
      <MemoryRouter>
        <AIJobEditorPage />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByLabelText('Client Company')).toHaveValue('c-1')
    })

    fireEvent.change(screen.getByLabelText('Role Title'), {
      target: { value: 'Senior Backend Engineer' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Generate AI Job Draft' }))

    await waitFor(() => {
      expect(screen.getByText('86 / 100')).toBeInTheDocument()
    })

    expect(
      screen.queryByRole('button', { name: /publish to indeed/i }),
    ).not.toBeInTheDocument()
  })
})
