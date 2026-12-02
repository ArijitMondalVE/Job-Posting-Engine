import { apiClient } from '@/services/api'
import type {
  AuditTimelineItem,
  AuthorizationTemplate,
  CompanyAuthorization,
  CompanyConsent,
  CompanyDocument,
  CompanyOnboarding,
  CompanyRepresentative,
  CompanyVerification,
} from '@/types/onboarding'

export async function startVerificationApi(companyId: string): Promise<CompanyVerification> {
  const { data } = await apiClient.post<CompanyVerification>(
    `/companies/${companyId}/verification/start`,
    {},
  )
  return data
}

export async function fetchVerificationHistoryApi(
  companyId: string,
): Promise<CompanyVerification[]> {
  const { data } = await apiClient.get<CompanyVerification[]>(
    `/companies/${companyId}/verification/history`,
  )
  return data
}

export async function reviewVerificationApi(
  companyId: string,
  verificationId: string,
  decision: 'VERIFIED' | 'FAILED',
  reason: string,
): Promise<CompanyVerification> {
  const { data } = await apiClient.post<CompanyVerification>(
    `/companies/${companyId}/verification/${verificationId}/review`,
    { decision, reason },
  )
  return data
}

export async function fetchRepresentativesApi(
  companyId: string,
): Promise<CompanyRepresentative[]> {
  const { data } = await apiClient.get<CompanyRepresentative[]>(
    `/companies/${companyId}/representatives`,
  )
  return data
}

export async function createRepresentativeApi(
  companyId: string,
  payload: {
    full_name: string
    business_email: string
    job_title: string
    phone_number?: string
    representative_type: string
  },
): Promise<CompanyRepresentative> {
  const { data } = await apiClient.post<CompanyRepresentative>(
    `/companies/${companyId}/representatives`,
    payload,
  )
  return data
}

export async function reviewRepresentativeApi(
  companyId: string,
  repId: string,
  decision: 'APPROVED' | 'REJECTED',
  notes: string,
): Promise<CompanyRepresentative> {
  const { data } = await apiClient.post<CompanyRepresentative>(
    `/companies/${companyId}/representatives/${repId}/review`,
    { decision, notes },
  )
  return data
}

export async function fetchDocumentsApi(companyId: string): Promise<CompanyDocument[]> {
  const { data } = await apiClient.get<CompanyDocument[]>(`/companies/${companyId}/documents`)
  return data
}

export async function uploadDocumentApi(
  companyId: string,
  documentType: string,
  file: File,
): Promise<CompanyDocument> {
  const formData = new FormData()
  formData.append('document_type', documentType)
  formData.append('file', file)
  const { data } = await apiClient.post<CompanyDocument>(
    `/companies/${companyId}/documents`,
    formData,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  )
  return data
}

export async function reviewDocumentApi(
  companyId: string,
  docId: string,
  decision: 'ACCEPTED' | 'REJECTED',
  reason?: string,
): Promise<CompanyDocument> {
  const { data } = await apiClient.post<CompanyDocument>(
    `/companies/${companyId}/documents/${docId}/review`,
    { decision, reason },
  )
  return data
}

export async function createDocumentAccessUrlApi(
  companyId: string,
  docId: string,
): Promise<{ access_url: string; expires_in_seconds: number }> {
  const { data } = await apiClient.post<{ access_url: string; expires_in_seconds: number }>(
    `/companies/${companyId}/documents/${docId}/access-url`,
    {},
  )
  return data
}

export async function fetchAuthorizationTemplateApi(
  companyId: string,
): Promise<AuthorizationTemplate> {
  const { data } = await apiClient.get<AuthorizationTemplate>(
    `/companies/${companyId}/authorization-templates`,
  )
  return data
}

export async function fetchAuthorizationsApi(companyId: string): Promise<CompanyAuthorization[]> {
  const { data } = await apiClient.get<CompanyAuthorization[]>(
    `/companies/${companyId}/authorizations`,
  )
  return data
}

export async function requestAuthorizationApi(
  companyId: string,
  payload: {
    representative_id: string
    selected_scopes: string[]
    consent_accepted: boolean
    consent_version: string
  },
): Promise<CompanyAuthorization> {
  const { data } = await apiClient.post<CompanyAuthorization>(
    `/companies/${companyId}/authorizations`,
    payload,
  )
  return data
}

export async function reviewAuthorizationApi(
  companyId: string,
  authId: string,
  decision: 'APPROVED' | 'REJECTED',
  notes: string,
): Promise<CompanyAuthorization> {
  const { data } = await apiClient.post<CompanyAuthorization>(
    `/companies/${companyId}/authorizations/${authId}/review`,
    { decision, notes },
  )
  return data
}

export async function revokeAuthorizationApi(
  companyId: string,
  authId: string,
  reason: string,
): Promise<CompanyAuthorization> {
  const { data } = await apiClient.post<CompanyAuthorization>(
    `/companies/${companyId}/authorizations/${authId}/revoke`,
    { reason },
  )
  return data
}

export async function fetchConsentsApi(companyId: string): Promise<CompanyConsent[]> {
  const { data } = await apiClient.get<CompanyConsent[]>(`/companies/${companyId}/consents`)
  return data
}

export async function withdrawConsentApi(
  companyId: string,
  consentId: string,
  reason: string,
): Promise<CompanyConsent> {
  const { data } = await apiClient.post<CompanyConsent>(
    `/companies/${companyId}/consents/${consentId}/withdraw`,
    { reason },
  )
  return data
}

export async function fetchOnboardingApi(companyId: string): Promise<CompanyOnboarding> {
  const { data } = await apiClient.get<CompanyOnboarding>(`/companies/${companyId}/onboarding`)
  return data
}

export async function completeOnboardingApi(
  companyId: string,
  notes?: string,
): Promise<CompanyOnboarding> {
  const { data } = await apiClient.post<CompanyOnboarding>(
    `/companies/${companyId}/onboarding/complete`,
    { notes },
  )
  return data
}

export async function activateCompanyApi(
  companyId: string,
  paymentVerified: boolean,
  reason: string,
): Promise<void> {
  await apiClient.post(`/companies/${companyId}/activate`, {
    payment_verified: paymentVerified,
    reason,
  })
}

export async function fetchCompanyAuditLogsApi(companyId: string): Promise<AuditTimelineItem[]> {
  const { data } = await apiClient.get<AuditTimelineItem[]>(
    `/companies/${companyId}/audit-logs`,
  )
  return data
}
