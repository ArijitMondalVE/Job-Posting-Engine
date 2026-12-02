import { apiClient } from '@/services/api'
import type {
  CompanyDetail,
  CompanyListResponse,
  CompanyOverview,
  DiscoverCompaniesPayload,
  DiscoveryJob,
  RegistrySource,
} from '@/types/company'

export async function fetchRegistrySources(): Promise<RegistrySource[]> {
  const { data } = await apiClient.get<RegistrySource[]>('/companies/registry-sources')
  return data
}

export async function fetchCompanyOverview(): Promise<CompanyOverview> {
  const { data } = await apiClient.get<CompanyOverview>('/companies/overview')
  return data
}

export interface ListCompaniesParams {
  page?: number
  page_size?: number
  search?: string
  country_code?: string
  registry_source?: string
  company_status?: string
  lifecycle_status?: string
}

export async function fetchCompanies(params: ListCompaniesParams): Promise<CompanyListResponse> {
  const { data } = await apiClient.get<CompanyListResponse>('/companies', { params })
  return data
}

export async function fetchCompanyDetail(companyId: string): Promise<CompanyDetail> {
  const { data } = await apiClient.get<CompanyDetail>(`/companies/${companyId}`)
  return data
}

export async function discoverCompanies(
  payload: DiscoverCompaniesPayload,
): Promise<DiscoveryJob> {
  const { data } = await apiClient.post<DiscoveryJob>('/companies/discover', payload)
  return data
}

export async function refreshCompany(companyId: string): Promise<CompanyDetail> {
  const { data } = await apiClient.post<CompanyDetail>(`/companies/${companyId}/refresh`, {})
  return data
}

export async function fetchDiscoveryJobs(): Promise<DiscoveryJob[]> {
  const { data } = await apiClient.get<DiscoveryJob[]>('/companies/discovery-jobs')
  return data
}

export async function exportCompaniesCsv(): Promise<Blob> {
  const { data } = await apiClient.get<Blob>('/companies/export', { responseType: 'blob' })
  return data
}
