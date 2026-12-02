export interface JobModificationProposal {
  id: string
  company_id: string
  job_id: string
  source_version_id: string
  accepted_version_id: string | null
  proposal_type: string
  status: string
  original_work_arrangement: string
  proposed_work_arrangement: string
  requested_changes: {
    instructions?: string | null
    target_work_arrangement?: string
    remote_eligibility_result?: string | null
  }
  proposed_changes: {
    structured_output?: {
      title?: string
      summary?: string
      responsibilities?: string[]
      required_qualifications?: string[]
      skills?: string[]
      workplace_type?: string
    }
    comparison?: {
      original_title?: string
      modified_title?: string
      original_work_arrangement?: string
      modified_work_arrangement?: string
      original_description?: string
      modified_description?: string
      responsibilities_added?: string[]
      responsibilities_removed?: string[]
      requirements_added?: string[]
      requirements_removed?: string[]
      skills_added?: string[]
      skills_removed?: string[]
      employment_conditions_changed?: boolean
    }
    material_change_summary?: {
      is_material?: boolean
      categories?: string[]
    }
  }
  provenance_data: {
    field_provenance?: Record<string, string>
    unsupported_claims?: string[]
    missing_information?: string[]
  }
  validation_result: {
    is_valid?: boolean
    errors?: Array<{ code: string; message: string }>
    warnings?: Array<{ code: string; message: string }>
  }
  quality_score: number
  ai_provider: string
  ai_model: string
  idempotency_key: string
  created_by: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
}

export interface RemoteEligibilityEvaluation {
  id: string
  company_id: string
  job_id: string
  source_version_id: string
  target_work_arrangement: string
  result:
    | 'ELIGIBLE'
    | 'INELIGIBLE'
    | 'REQUIRES_REVIEW'
    | 'INSUFFICIENT_INFORMATION'
  criteria_results: Record<string, unknown>
  evidence_references: string[]
  missing_information: string[]
  warnings: string[]
  blocking_reasons: string[]
  evaluator_version: string
  evaluated_by: string | null
  created_at: string
}

export interface JobVersionComparison {
  id: string
  job_id: string
  source_version_id: string
  target_version_id: string
  comparison_data: Record<string, unknown>
  material_change_summary: {
    is_material: boolean
    categories: string[]
  }
  created_by: string | null
  created_at: string
}
