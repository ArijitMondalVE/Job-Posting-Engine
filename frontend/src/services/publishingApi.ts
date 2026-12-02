import { apiClient } from '@/services/api'
import type {
  JobApprovalActionRecord,
  JobApprovalListResponse,
  JobApprovalRecord,
  JobPublishingRequestRecord,
  JobPublishingStatusResponse,
  PublishingEligibilityRecord,
} from '@/types/publishing'

export async function submitJobForApprovalApi(
  jobId: string,
  payload: { version_number?: number; submission_note?: string },
): Promise<JobApprovalRecord> {
  const { data } = await apiClient.post<JobApprovalRecord>(
    `/jobs/${jobId}/submit-approval`,
    payload,
  )
  return data
}

export async function listApprovalsApi(params?: {
  status?: string
  company_id?: string
  limit?: number
  offset?: number
}): Promise<JobApprovalListResponse> {
  const { data } = await apiClient.get<JobApprovalListResponse>('/approvals', {
    params,
  })
  return data
}

export async function approveApprovalApi(
  approvalId: string,
  comment?: string,
): Promise<JobApprovalRecord> {
  const { data } = await apiClient.post<JobApprovalRecord>(
    `/approvals/${approvalId}/approve`,
    { comment },
  )
  return data
}

export async function rejectApprovalApi(
  approvalId: string,
  comment: string,
): Promise<JobApprovalRecord> {
  const { data } = await apiClient.post<JobApprovalRecord>(
    `/approvals/${approvalId}/reject`,
    { comment },
  )
  return data
}

export async function requestChangesApprovalApi(
  approvalId: string,
  comment: string,
): Promise<JobApprovalRecord> {
  const { data } = await apiClient.post<JobApprovalRecord>(
    `/approvals/${approvalId}/request-changes`,
    { comment },
  )
  return data
}

export async function getApprovalHistoryApi(
  approvalId: string,
): Promise<JobApprovalActionRecord[]> {
  const { data } = await apiClient.get<JobApprovalActionRecord[]>(
    `/approvals/${approvalId}/history`,
  )
  return data
}

export async function evaluatePublishingEligibilityApi(
  jobId: string,
  payload?: { version_number?: number; target_provider?: string },
): Promise<PublishingEligibilityRecord> {
  const { data } = await apiClient.post<PublishingEligibilityRecord>(
    `/jobs/${jobId}/publishing-eligibility`,
    payload ?? {},
  )
  return data
}

export async function createPublishingRequestApi(
  jobId: string,
  payload: {
    version_number?: number
    operation?: string
    confirmed_by_user: boolean
    provider?: string
    idempotency_key?: string
  },
): Promise<{ publishing_request: JobPublishingRequestRecord; idempotent_replay: boolean }> {
  const { data } = await apiClient.post(
    `/jobs/${jobId}/publishing-requests`,
    payload,
  )
  return data
}

export async function listPublishingRequestsApi(params?: {
  status?: string
  company_id?: string
  limit?: number
  offset?: number
}): Promise<{ items: JobPublishingRequestRecord[]; total: number }> {
  const { data } = await apiClient.get('/publishing/requests', { params })
  return data
}

export async function getJobPublishingStatusApi(
  jobId: string,
): Promise<JobPublishingStatusResponse> {
  const { data } = await apiClient.get<JobPublishingStatusResponse>(
    `/jobs/${jobId}/publishing-status`,
  )
  return data
}

export async function reconcilePublishingRequestApi(
  requestId: string,
): Promise<JobPublishingRequestRecord> {
  const { data } = await apiClient.post<JobPublishingRequestRecord>(
    `/publishing/requests/${requestId}/reconcile`,
    {},
  )
  return data
}

export async function expireJobApi(
  jobId: string,
  reason?: string,
): Promise<JobPublishingRequestRecord> {
  const { data } = await apiClient.post<JobPublishingRequestRecord>(
    `/jobs/${jobId}/expire`,
    { reason },
  )
  return data
}

export async function fetchIndeedXmlFeedApi(companyId?: string): Promise<string> {
  const { data } = await apiClient.get<string>('/publishing/indeed-feed.xml', {
    params: companyId ? { company_id: companyId } : undefined,
    responseType: 'text',
  })
  return data
}
