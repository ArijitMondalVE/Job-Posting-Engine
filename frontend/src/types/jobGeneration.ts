export interface JobStructuredData {
  title: string
  summary: string
  responsibilities: string[]
  required_qualifications: string[]
  preferred_qualifications: string[]
  skills: string[]
  employment_type: string
  workplace_type: string
  location: string | null
  salary_min: number | null
  salary_max: number | null
  salary_currency: string | null
  benefits: string[]
  application_instructions: string | null
  disclaimer: string | null
  source_facts_used: string[]
}

export interface JobRecord {
  id: string
  company_id: string
  title: string
  normalized_title: string
  structured_data: JobStructuredData
  employment_type: string
  work_arrangement: string
  location: string
  status: string
  current_version_number: number
  created_by: string | null
  updated_by: string | null
  created_at: string
  updated_at: string
}

export interface JobGenerationRequestRecord {
  id: string
  company_id: string
  job_id: string | null
  requested_by: string | null
  provider: string
  model: string
  request_status: string
  idempotency_key: string
  error_details: string | null
  created_at: string
  completed_at: string | null
}

export interface ValidationIssue {
  code: string
  field: string
  severity: 'error' | 'warning'
  message: string
}

export interface JobValidationResult {
  is_valid: boolean
  status_recommendation: string
  errors: ValidationIssue[]
  warnings: ValidationIssue[]
  provenance_checks: Record<string, boolean>
}

export interface JobGenerationVersion {
  id: string
  job_id: string
  version_number: number
  structured_output: JobStructuredData
  provenance_metadata: Record<string, unknown>
  provider_metadata: Record<string, unknown>
  prompt_version: string
  validation_result: JobValidationResult
  quality_score: number
  created_by: string | null
  created_at: string
}

export interface JobQualityEvaluation {
  id: string
  job_version_id: string
  overall_score: number
  criterion_scores: Record<string, number>
  warnings: string[]
  improvement_suggestions: string[]
  evaluated_at: string
}

export interface DuplicateJobMatch {
  job_id: string
  title: string
  location: string
  status: string
  similarity: number
}

export interface JobGeneratePayload {
  company_id: string
  role_title: string
  department?: string
  employment_type: string
  workplace_type: string
  seniority_level?: string
  location?: string
  salary_min?: number | null
  salary_max?: number | null
  salary_currency?: string
  benefits: string[]
  skills: string[]
  responsibilities_seed: string[]
  qualifications_seed: string[]
  tone: string
  target_length: string
  additional_instructions?: string
}

export interface JobGenerateResponse {
  job: JobRecord
  generation_request: JobGenerationRequestRecord
  version: JobGenerationVersion
  quality_evaluation: JobQualityEvaluation
  duplicate_warnings: DuplicateJobMatch[]
  idempotent_replay: boolean
}

export interface JobDetailResponse {
  job: JobRecord
  current_version: JobGenerationVersion | null
  quality_evaluation: JobQualityEvaluation | null
}

export interface JobListResponse {
  items: JobRecord[]
  total: number
  limit: number
  offset: number
}
