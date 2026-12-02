import { apiClient } from '@/services/api'
import type {
  CareerSiteReadiness,
  ClientIntegration,
  CommercialSubscription,
  EligibilityEvaluation,
  EmployerMapping,
  IndeedPartnerConfig,
  SyncEvent,
} from '@/types/indeed'

export async function fetchPartnerConfigApi(): Promise<IndeedPartnerConfig> {
  const { data } = await apiClient.get<IndeedPartnerConfig>('/indeed/integration')
  return data
}

export async function runPartnerHealthCheckApi(): Promise<{
  healthy: boolean
  environment: string
  production_publishing_enabled: boolean
}> {
  const { data } = await apiClient.post('/indeed/integration/health-check', {})
  return data
}

export async function fetchEmployerMappingApi(
  companyId: string,
): Promise<EmployerMapping | null> {
  const { data } = await apiClient.get<EmployerMapping | null>(
    `/companies/${companyId}/indeed/employer`,
  )
  return data
}

export async function createEmployerMappingApi(
  companyId: string,
  payload: {
    indeed_employer_id: string
    employer_display_name: string
    employer_type: string
    approve: boolean
  },
): Promise<EmployerMapping> {
  const { data } = await apiClient.post<EmployerMapping>(
    `/companies/${companyId}/indeed/employer/mapping`,
    payload,
  )
  return data
}

export async function fetchSubscriptionApi(
  companyId: string,
): Promise<CommercialSubscription | null> {
  const { data } = await apiClient.get<CommercialSubscription | null>(
    `/companies/${companyId}/indeed/subscription`,
  )
  return data
}

export async function fetchCareerSiteApi(
  companyId: string,
): Promise<CareerSiteReadiness | null> {
  const { data } = await apiClient.get<CareerSiteReadiness | null>(
    `/companies/${companyId}/indeed/career-site`,
  )
  return data
}

export async function fetchEligibilityApi(
  companyId: string,
): Promise<EligibilityEvaluation | null> {
  const { data } = await apiClient.get<EligibilityEvaluation | null>(
    `/companies/${companyId}/indeed/eligibility`,
  )
  return data
}

export async function evaluateEligibilityApi(
  companyId: string,
): Promise<EligibilityEvaluation> {
  const { data } = await apiClient.post<EligibilityEvaluation>(
    `/companies/${companyId}/indeed/eligibility/evaluate`,
    {},
  )
  return data
}

export async function fetchClientIntegrationApi(
  companyId: string,
): Promise<ClientIntegration | null> {
  const { data } = await apiClient.get<ClientIntegration | null>(
    `/companies/${companyId}/indeed/integration`,
  )
  return data
}

export async function requestClientIntegrationApi(
  companyId: string,
): Promise<ClientIntegration> {
  const { data } = await apiClient.post<ClientIntegration>(
    `/companies/${companyId}/indeed/integration/request`,
    {},
  )
  return data
}

export async function optOutClientApi(
  companyId: string,
  reason: string,
): Promise<ClientIntegration> {
  const { data } = await apiClient.post<ClientIntegration>(
    `/companies/${companyId}/indeed/integration/opt-out`,
    { reason },
  )
  return data
}

export async function fetchSyncEventsApi(companyId: string): Promise<SyncEvent[]> {
  const { data } = await apiClient.get<SyncEvent[]>(
    `/companies/${companyId}/indeed/sync/events`,
  )
  return data
}

export async function reconcileSyncApi(companyId: string): Promise<SyncEvent> {
  const { data } = await apiClient.post<SyncEvent>(
    `/companies/${companyId}/indeed/sync/reconcile`,
    {},
  )
  return data
}
