import { apiClient } from '@/services/api'
import type {
  DuplicateJobMatch,
  JobDetailResponse,
  JobGeneratePayload,
  JobGenerateResponse,
  JobGenerationVersion,
  JobListResponse,
  JobQualityEvaluation,
  JobRecord,
  JobValidationResult,
} from '@/types/jobGeneration'

export async function generateJobApi(
  payload: JobGeneratePayload,
): Promise<JobGenerateResponse> {
  const { data } = await apiClient.post<JobGenerateResponse>(
    '/job-generation/generate',
    payload,
  )
  return data
}

export async function listJobsApi(params?: {
  company_id?: string
  status?: string
  search?: string
  limit?: number
  offset?: number
}): Promise<JobListResponse> {
  const { data } = await apiClient.get<JobListResponse>('/jobs', { params })
  return data
}

export async function getJobDetailApi(jobId: string): Promise<JobDetailResponse> {
  const { data } = await apiClient.get<JobDetailResponse>(`/jobs/${jobId}`)
  return data
}

export async function updateJobManuallyApi(
  jobId: string,
  payload: {
    title?: string
    summary?: string
    responsibilities?: string[]
    required_qualifications?: string[]
    preferred_qualifications?: string[]
    skills?: string[]
    employment_type?: string
    work_arrangement?: string
    location?: string
  },
): Promise<JobDetailResponse> {
  const { data } = await apiClient.patch<JobDetailResponse>(`/jobs/${jobId}`, payload)
  return data
}

export async function regenerateJobApi(
  jobId: string,
  payload: Partial<JobGeneratePayload>,
): Promise<JobGenerateResponse> {
  const { data } = await apiClient.post<JobGenerateResponse>(
    `/jobs/${jobId}/regenerate`,
    payload,
  )
  return data
}

export async function validateJobApi(jobId: string): Promise<{
  job: JobRecord
  validation_result: JobValidationResult
  quality_evaluation: JobQualityEvaluation
}> {
  const { data } = await apiClient.post(`/jobs/${jobId}/validate`, {})
  return data
}

export async function archiveJobApi(jobId: string): Promise<JobRecord> {
  const { data } = await apiClient.post<JobRecord>(`/jobs/${jobId}/archive`, {})
  return data
}

export async function listJobVersionsApi(
  jobId: string,
): Promise<JobGenerationVersion[]> {
  const { data } = await apiClient.get<JobGenerationVersion[]>(
    `/jobs/${jobId}/versions`,
  )
  return data
}

export async function checkDuplicatesApi(jobId: string): Promise<{
  job_id: string
  has_potential_duplicates: boolean
  matches: DuplicateJobMatch[]
}> {
  const { data } = await apiClient.post(`/jobs/${jobId}/duplicate-check`, {})
  return data
}
