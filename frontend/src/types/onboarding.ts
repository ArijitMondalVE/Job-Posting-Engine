export interface CompanyVerification {
  id: string
  company_id: string
  verification_reference: string
  verification_status: string
  verification_type: string
  registration_number_checked: string | null
  legal_name_checked: string | null
  company_status_checked: string | null
  registered_address_checked: string | null
  registry_data_snapshot: {
    matched_fields?: string[]
    mismatches?: { field: string; stored: string; registry: string }[]
    missing_fields?: string[]
    is_live_source?: boolean
  }
  verification_method: string
  verification_notes: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  created_at: string
}

export interface CompanyRepresentative {
  id: string
  company_id: string
  user_id: string | null
  full_name: string
  business_email: string
  job_title: string
  phone_number: string | null
  representative_type: string
  identity_verification_status: string
  authority_verification_status: string
  verification_notes: string | null
  created_at: string
}

export interface CompanyDocument {
  id: string
  company_id: string
  document_type: string
  original_filename: string
  mime_type: string
  file_size: number
  checksum_sha256: string
  document_status: string
  uploaded_at: string
  rejection_reason: string | null
}

export interface AuthorizationScopeItem {
  id: string
  scope_code: string
  is_granted: boolean
  granted_at: string | null
  revoked_at: string | null
}

export interface CompanyAuthorization {
  id: string
  company_id: string
  representative_id: string
  authorization_reference: string
  authorization_status: string
  authorization_version: string
  review_notes: string | null
  authorized_at: string | null
  revoked_at: string | null
  revocation_reason: string | null
  scopes: AuthorizationScopeItem[]
  created_at: string
}

export interface AuthorizationTemplate {
  version: string
  legal_notice: string
  consent_text: string
  scopes: { scope_code: string; title: string; description: string }[]
}

export interface CompanyConsent {
  id: string
  consent_type: string
  consent_version: string
  consent_status: string
  consent_text_snapshot: string
  accepted_at: string | null
  withdrawn_at: string | null
  withdrawal_reason: string | null
}

export interface CompanyOnboarding {
  id: string
  company_id: string
  onboarding_reference: string
  onboarding_status: string
  checklist_json: Record<string, boolean>
  started_at: string | null
  completed_at: string | null
  completion_notes: string | null
}

export interface AuditTimelineItem {
  id: string
  actor_user_id: string | null
  action: string
  resource_type: string
  resource_id: string | null
  timestamp: string
  metadata_json: Record<string, unknown>
}
