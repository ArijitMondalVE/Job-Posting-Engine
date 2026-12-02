import { apiClient } from '@/services/api'
import type {
  DNSChangePlan,
  DNSRecordItem,
  DomainItem,
  EmailConfig,
  OwnershipChallenge,
  ProviderConnection,
} from '@/types/domain'

export async function fetchDomainsApi(companyId: string): Promise<DomainItem[]> {
  const { data } = await apiClient.get<DomainItem[]>(`/companies/${companyId}/domains`)
  return data
}

export async function createDomainApi(
  companyId: string,
  domainName: string,
): Promise<DomainItem> {
  const { data } = await apiClient.post<DomainItem>(`/companies/${companyId}/domains`, {
    domain_name: domainName,
  })
  return data
}

export async function issueOwnershipChallengeApi(
  companyId: string,
  domainId: string,
): Promise<OwnershipChallenge> {
  const { data } = await apiClient.post<OwnershipChallenge>(
    `/companies/${companyId}/domains/${domainId}/ownership-verification`,
    {},
  )
  return data
}

export async function checkOwnershipApi(
  companyId: string,
  domainId: string,
): Promise<OwnershipChallenge> {
  const { data } = await apiClient.post<OwnershipChallenge>(
    `/companies/${companyId}/domains/${domainId}/ownership-verification/check`,
    {},
  )
  return data
}

export async function fetchProviderConnectionsApi(
  companyId: string,
  domainId: string,
): Promise<ProviderConnection[]> {
  const { data } = await apiClient.get<ProviderConnection[]>(
    `/companies/${companyId}/domains/${domainId}/provider-connections`,
  )
  return data
}

export async function connectDnsProviderApi(
  companyId: string,
  domainId: string,
  providerName: string,
): Promise<ProviderConnection> {
  const { data } = await apiClient.post<ProviderConnection>(
    `/companies/${companyId}/domains/${domainId}/provider-connections`,
    { provider_type: 'DNS', provider_name: providerName, api_token: '' },
  )
  return data
}

export async function syncDnsApi(
  companyId: string,
  domainId: string,
): Promise<{ records: DNSRecordItem[]; warnings: string[] }> {
  const { data } = await apiClient.post<{ records: DNSRecordItem[]; warnings: string[] }>(
    `/companies/${companyId}/domains/${domainId}/dns/sync`,
    {},
  )
  return data
}

export async function fetchDnsRecordsApi(
  companyId: string,
  domainId: string,
): Promise<DNSRecordItem[]> {
  const { data } = await apiClient.get<DNSRecordItem[]>(
    `/companies/${companyId}/domains/${domainId}/dns/records`,
  )
  return data
}

export async function fetchChangePlansApi(
  companyId: string,
  domainId: string,
): Promise<DNSChangePlan[]> {
  const { data } = await apiClient.get<DNSChangePlan[]>(
    `/companies/${companyId}/domains/${domainId}/dns/change-plans`,
  )
  return data
}

export async function approveChangePlanApi(
  companyId: string,
  domainId: string,
  planId: string,
  confirmDestructive = false,
): Promise<DNSChangePlan> {
  const { data } = await apiClient.post<DNSChangePlan>(
    `/companies/${companyId}/domains/${domainId}/dns/change-plans/${planId}/approve`,
    { confirm_destructive: confirmDestructive },
  )
  return data
}

export async function executeChangePlanApi(
  companyId: string,
  domainId: string,
  planId: string,
): Promise<DNSChangePlan> {
  const { data } = await apiClient.post<DNSChangePlan>(
    `/companies/${companyId}/domains/${domainId}/dns/change-plans/${planId}/execute`,
    {},
  )
  return data
}

export async function rollbackChangePlanApi(
  companyId: string,
  domainId: string,
  planId: string,
): Promise<DNSChangePlan> {
  const { data } = await apiClient.post<DNSChangePlan>(
    `/companies/${companyId}/domains/${domainId}/dns/change-plans/${planId}/rollback`,
    {},
  )
  return data
}

export async function fetchEmailConfigsApi(
  companyId: string,
  domainId: string,
): Promise<EmailConfig[]> {
  const { data } = await apiClient.get<EmailConfig[]>(
    `/companies/${companyId}/domains/${domainId}/email/configurations`,
  )
  return data
}

export async function configureEmailApi(
  companyId: string,
  domainId: string,
  emailProvider = 'mock_email',
): Promise<{ configuration: EmailConfig; dns_change_plan: DNSChangePlan }> {
  const { data } = await apiClient.post<{
    configuration: EmailConfig
    dns_change_plan: DNSChangePlan
  }>(`/companies/${companyId}/domains/${domainId}/email/configurations`, {
    email_provider: emailProvider,
  })
  return data
}

export async function verifyEmailApi(
  companyId: string,
  domainId: string,
  configId: string,
): Promise<EmailConfig> {
  const { data } = await apiClient.post<EmailConfig>(
    `/companies/${companyId}/domains/${domainId}/email/configurations/${configId}/verify`,
    {},
  )
  return data
}
