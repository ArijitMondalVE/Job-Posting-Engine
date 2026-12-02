import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AnalyticsPage } from '@/pages/AnalyticsPage'
import * as analyticsApi from '@/services/analyticsApi'
import { useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

vi.mock('@/services/analyticsApi', () => ({
  fetchPlatformOverviewApi: vi.fn().mockResolvedValue({
    total_registered_companies: 12,
    verified_companies: 8,
    authorized_companies: 6,
    active_paid_clients: 5,
    suspended_companies: 1,
    opted_out_companies: 0,
    total_jobs_generated: 40,
    jobs_awaiting_approval: 4,
    approved_jobs: 25,
    rejected_jobs: 3,
    confirmed_published_jobs: 18,
    failed_publishing_operations: 2,
    jobs_requiring_reconciliation: 1,
    active_automation_workflows: 3,
    approval_rate: 0.8929,
    publishing_confirmation_rate: 0.9,
    workflow_success_rate: 0.95,
    average_ai_quality_score: 84.5,
    evaluated_job_versions_count: 35,
  }),
  fetchPublishingAnalyticsApi: vi.fn().mockResolvedValue({
    total_requests: 21,
    confirmed_published: 18,
    failed: 2,
    unknown_reconciliation_backlog: 1,
    pending: 0,
    expired: 0,
    publishing_confirmation_rate: 0.9,
    publishing_failure_rate: 0.1,
    employer_mappings_count: 5,
  }),
  fetchAIAnalyticsApi: vi.fn().mockResolvedValue({
    generation_requests_total: 40,
    generation_completed: 38,
    generation_failed: 2,
    quality_distribution: { '0_49': 1, '50_69': 4, '70_84': 10, '85_100': 20 },
    evaluated_versions_count: 35,
    average_quality_score: 84.5,
  }),
  fetchModificationAnalyticsApi: vi.fn().mockResolvedValue({
    total_proposals: 10,
    accepted_proposals: 7,
    rejected_proposals: 2,
    remote_eligibility_total: 6,
    remote_eligible: 3,
    remote_ineligible: 2,
    remote_requires_review: 0,
    remote_insufficient_information: 1,
  }),
  fetchSystemHealthApi: vi.fn().mockResolvedValue({
    overall_status: 'DEGRADED',
    api: { status: 'HEALTHY' },
    database: { status: 'HEALTHY', latency_ms: 4.2 },
    redis: { status: 'UNAVAILABLE', latency_ms: null },
    queues: { status: 'HEALTHY', pending_outbox_events: 0, expired_worker_leases: 0 },
    checked_at: new Date().toISOString(),
  }),
  listAlertsApi: vi.fn().mockResolvedValue([]),
  listReportsApi: vi.fn().mockResolvedValue([]),
  acknowledgeAlertApi: vi.fn(),
  resolveAlertApi: vi.fn(),
  generateReportApi: vi.fn().mockResolvedValue({
    id: 'rep-1',
    report_type: 'COMPANY_PERFORMANCE',
    output_format: 'CSV',
    company_id: null,
    status: 'COMPLETED',
    row_count: 5,
    created_at: new Date().toISOString(),
  }),
}))

describe('AnalyticsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    useAuthStore.setState({
      user: {
        id: 'u-admin',
        email: 'admin@example.com',
        full_name: 'Admin',
        is_active: true,
        is_superuser: true,
        is_verified: true,
        created_at: new Date().toISOString(),
        last_login_at: null,
        roles: ['SUPER_ADMIN'],
        permissions: ['analytics.read', 'analytics.reports.create', 'analytics.alerts.manage'],
        company_ids: [],
      } as AuthUser,
    })
  })

  it('renders KPI cards, system health, and generates a CSV report', async () => {
    render(<AnalyticsPage />)

    await waitFor(() => {
      expect(screen.getByText('5 / 12')).toBeInTheDocument()
      expect(screen.getByText('84.5')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'health' }))
    expect(screen.getByText('DEGRADED')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'reports' }))
    fireEvent.click(screen.getByRole('button', { name: 'Generate Report' }))

    await waitFor(() => {
      expect(analyticsApi.generateReportApi).toHaveBeenCalledTimes(1)
    })
  })
})
