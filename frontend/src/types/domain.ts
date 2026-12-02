export interface DomainItem {
  id: string
  company_id: string
  domain_name: string
  normalized_domain_name: string
  registrar_name: string | null
  dns_provider: string | null
  domain_status: string
  ownership_verification_status: string
  management_status: string
  last_dns_checked_at: string | null
  created_at: string
}

export interface OwnershipChallenge {
  id: string
  domain_id: string
  verification_method: string
  challenge_value: string
  verification_status: string
  expires_at: string
  verified_at: string | null
  attempt_count: number
  failure_reason: string | null
}

export interface ProviderConnection {
  id: string
  provider_type: string
  provider_name: string
  connection_status: string
  connected_at: string
}

export interface DNSRecordItem {
  id: string
  domain_id: string
  record_type: string
  record_name: string
  record_value: string
  priority: number | null
  ttl: number
  source: string
  managed_by_platform: boolean
  last_synced_at: string
}

export interface DNSChangeItem {
  id: string
  operation: string
  record_type: string
  record_name: string
  previous_value: string | null
  proposed_value: string | null
  proposed_ttl: number | null
  item_status: string
}

export interface DNSChangePlan {
  id: string
  domain_id: string
  plan_reference: string
  purpose: string
  change_status: string
  rollback_plan: Record<string, unknown>
  failure_summary: string | null
  items: DNSChangeItem[]
  created_at: string
}

export interface EmailConfig {
  id: string
  domain_id: string
  email_provider: string
  configuration_status: string
  mx_verified: boolean
  spf_verified: boolean
  dkim_verified: boolean
  dmarc_verified: boolean
  last_checked_at: string | null
}
