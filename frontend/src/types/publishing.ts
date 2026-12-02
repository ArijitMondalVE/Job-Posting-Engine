export interface JobApprovalRecord {
  id: string
  job_id: string
  job_version_id: string
  company_id: string
  submitted_by: string
  assigned_reviewer_id: string | null
  reviewed_by: string | null
  approval_status: string
  submission_note: string | null
  reviewer_comment: string | null
  quality_score_snapshot: number
  validation_snapshot: {
    is_valid?: boolean
    errors?: Array<{ message: string }>
    warnings?: Array<{ message: string }>
  }
  submitted_at: string
  reviewed_at: string | null
  created_at: string
  updated_at: string
}

export interface JobApprovalActionRecord {
  id: string
  approval_id: string
  job_id: string
  job_version_id: string
  actor_id: string | null
  action: string
  previous_status: string | null
  new_status: string
  comment: string | null
  action_metadata: Record<string, unknown>
  created_at: string
}

export interface JobApprovalListResponse {
  items: JobApprovalRecord[]
  total: number
  limit: number
  offset: number
}

export interface PublishingEligibilityRecord {
  id: string
  company_id: string
  job_id: string
  job_version_id: string
  outcome: 'ELIGIBLE' | 'INELIGIBLE' | 'REQUIRES_REVIEW'
  checks: Record<string, unknown>
  failure_reasons: string[]
  warnings: string[]
  remediation_actions: string[]
  evaluated_by: string | null
  evaluated_at: string
}

export interface JobPublishingRequestRecord {
  id: string
  job_id: string
  job_version_id: string
  company_id: string
  approval_id: string | null
  requested_by: string | null
  provider: string
  environment: string
  operation: string
  request_status: string
  idempotency_key: string
  attempt_count: number
  provider_reference: string | null
  sourced_posting_id: string | null
  mapping_version: string
  confirmed_by_user: boolean
  error_code: string | null
  error_message_safe: string | null
  requested_at: string
  completed_at: string | null
}

export interface JobPublishingEventRecord {
  id: string
  publishing_request_id: string
  job_id: string
  company_id: string
  event_type: string
  event_status: string
  details: Record<string, unknown>
  created_at: string
}

export interface JobPublishingStatusResponse {
  job_id: string
  job_status: string
  current_version_number: number
  latest_request: JobPublishingRequestRecord | null
  events: JobPublishingEventRecord[]
}
