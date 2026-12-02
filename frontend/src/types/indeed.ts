export interface IndeedPartnerConfig {
  id: string
  integration_name: string
  environment: string
  partner_status: string
  application_status: string
  developer_agreement_status: string
  job_sync_service_status: string
  indeed_apply_status: string
  api_base_url: string
  enabled: boolean
  production_publishing_enabled: boolean
  last_health_check_at: string | null
}

export interface EmployerMapping {
  id: string
  company_id: string
  indeed_employer_id: string
  employer_display_name: string
  employer_type: string
  mapping_status: string
  mapping_source: string
  created_at: string
}

export interface CommercialSubscription {
  id: string
  company_id: string
  subscription_status: string
  source_system: string
  verified_at: string | null
}

export interface CareerSiteReadiness {
  id: string
  company_id: string
  career_site_url: string | null
  career_site_status: string
  ownership_verified: boolean
  publicly_accessible: boolean
  is_job_source_of_truth: boolean
  validation_errors: string[]
}

export interface EligibilityEvaluation {
  id: string
  company_id: string
  policy_version: string
  outcome: string
  failed_checks: string[]
  warnings: string[]
  missing_requirements: string[]
  evaluated_at: string
}

export interface ClientIntegration {
  id: string
  company_id: string
  integration_status: string
  opt_out_requested_at: string | null
  opt_out_reason: string | null
  disabled_at: string | null
}

export interface SyncEvent {
  id: string
  event_type: string
  event_status: string
  idempotency_key: string
  created_at: string
}
