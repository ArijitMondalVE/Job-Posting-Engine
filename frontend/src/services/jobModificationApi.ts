import { apiClient } from '@/services/api'
import type {
  JobModificationProposal,
  JobVersionComparison,
  RemoteEligibilityEvaluation,
} from '@/types/jobModification'

export async function createModificationProposalApi(
  jobId: string,
  payload: {
    proposal_type: string
    instructions?: string
    target_work_arrangement?: string
    company_policy_permits_target?: boolean | null
    eligible_regions?: string[]
  },
): Promise<{ proposal: JobModificationProposal; idempotent_replay: boolean }> {
  const { data } = await apiClient.post(`/jobs/${jobId}/modifications`, payload)
  return data
}

export async function listJobModificationsApi(
  jobId: string,
): Promise<JobModificationProposal[]> {
  const { data } = await apiClient.get<JobModificationProposal[]>(
    `/jobs/${jobId}/modifications`,
  )
  return data
}

export async function acceptModificationProposalApi(
  proposalId: string,
  comment?: string,
): Promise<{
  proposal: JobModificationProposal
  new_version_id: string
  new_version_number: number
  job_status: string
}> {
  const { data } = await apiClient.post(`/modifications/${proposalId}/accept`, {
    comment,
  })
  return data
}

export async function rejectModificationProposalApi(
  proposalId: string,
  comment: string,
): Promise<JobModificationProposal> {
  const { data } = await apiClient.post<JobModificationProposal>(
    `/modifications/${proposalId}/reject`,
    { comment },
  )
  return data
}

export async function evaluateRemoteEligibilityApi(
  jobId: string,
  payload: {
    target_work_arrangement: string
    company_policy_permits?: boolean | null
    eligible_regions?: string[]
  },
): Promise<RemoteEligibilityEvaluation> {
  const { data } = await apiClient.post<RemoteEligibilityEvaluation>(
    `/jobs/${jobId}/remote-eligibility`,
    payload,
  )
  return data
}

export async function listRemoteEligibilityApi(
  jobId: string,
): Promise<RemoteEligibilityEvaluation[]> {
  const { data } = await apiClient.get<RemoteEligibilityEvaluation[]>(
    `/jobs/${jobId}/remote-eligibility`,
  )
  return data
}

export async function compareJobVersionsApi(
  jobId: string,
  sourceVersionId: string,
  targetVersionId: string,
): Promise<JobVersionComparison> {
  const { data } = await apiClient.get<JobVersionComparison>(
    `/jobs/${jobId}/compare`,
    {
      params: {
        source_version_id: sourceVersionId,
        target_version_id: targetVersionId,
      },
    },
  )
  return data
}
