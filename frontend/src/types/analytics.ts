export interface PlatformOverviewMetrics {
  total_registered_companies: number
  verified_companies: number
  authorized_companies: number
  active_paid_clients: number
  suspended_companies: number
  opted_out_companies: number
  total_jobs_generated: number
  jobs_awaiting_approval: number
  approved_jobs: number
  rejected_jobs: number
  confirmed_published_jobs: number
  failed_publishing_operations: number
  jobs_requiring_reconciliation: number
  active_automation_workflows: number
  approval_rate: number | null
  publishing_confirmation_rate: number | null
  workflow_success_rate: number | null
  average_ai_quality_score: number | null
  evaluated_job_versions_count: number
}

export interface PublishingAnalytics {
  total_requests: number
  confirmed_published: number
  failed: number
  unknown_reconciliation_backlog: number
  pending: number
  expired: number
  publishing_confirmation_rate: number | null
  publishing_failure_rate: number | null
  employer_mappings_count: number
}

export interface AIAnalytics {
  generation_requests_total: number
  generation_completed: number
  generation_failed: number
  quality_distribution: Record<string, number>
  evaluated_versions_count: number
  average_quality_score: number | null
}

export interface ModificationAnalytics {
  total_proposals: number
  accepted_proposals: number
  rejected_proposals: number
  remote_eligibility_total: number
  remote_eligible: number
  remote_ineligible: number
  remote_requires_review: number
  remote_insufficient_information: number
}

export interface SystemHealthStatus {
  overall_status: 'HEALTHY' | 'DEGRADED' | 'UNAVAILABLE' | 'UNKNOWN'
  api: { status: string }
  database: { status: string; latency_ms: number | null }
  redis: { status: string; latency_ms: number | null }
  queues: {
    status: string
    pending_outbox_events: number
    expired_worker_leases: number
  }
  checked_at: string
}

export interface SystemAlert {
  id: string
  alert_type: string
  severity: string
  status: string
  title: string
  description: string
  occurrence_count: number
  last_occurred_at: string
}

export interface ReportExecution {
  id: string
  report_type: string
  output_format: string
  company_id: string | null
  status: string
  row_count: number
  created_at: string
}
