export interface RegistrySource {
  id: string
  code: string
  name: string
  country_code: string
  source_type: string
  base_url: string
  documentation_url: string
  is_active: boolean
  requires_api_key: boolean
}

export interface CompanySummary {
  id: string
  legal_name: string
  trading_name: string | null
  registration_number: string
  country_code: string
  company_status: string
  company_type: string | null
  incorporation_date: string | null
  source_code: string
  source_name: string
  lifecycle_status?: string
  last_checked_at: string | null
  created_at: string
}

export interface CompanyIdentifier {
  id: string
  identifier_type: string
  identifier_value: string
  country_code: string
}

export interface CompanyProvenance {
  id: string
  source_reference: string
  retrieved_at: string
  source_updated_at: string | null
  source_payload_hash: string
}

export interface CompanyDetail extends CompanySummary {
  registered_address: string | null
  postal_code: string | null
  city: string | null
  region: string | null
  country: string | null
  dissolution_date: string | null
  industry_code: string | null
  industry_description: string | null
  website: string | null
  source_reference: string
  registry_last_updated_at: string | null
  identifiers: CompanyIdentifier[]
  provenance_records: CompanyProvenance[]
}

export interface CompanyListResponse {
  items: CompanySummary[]
  total: number
  page: number
  page_size: number
}

export interface DiscoveryJob {
  id: string
  requested_by_user_id: string | null
  registry_source_id: string
  registry_source_code: string
  search_query: string
  country_code: string
  status: string
  total_results: number
  imported_count: number
  updated_count: number
  skipped_count: number
  failed_count: number
  error_summary: string | null
  started_at: string | null
  completed_at: string | null
  created_at: string
}

export interface CompanyOverview {
  total_companies: number
  active_companies: number
  inactive_companies: number
  by_country: { country_code: string; count: number }[]
  lifecycle_counts?: Record<string, number>
  running_discovery_jobs: number
  recent_discoveries: DiscoveryJob[]
}

export interface DiscoverCompaniesPayload {
  country_code: string
  registry_source: string
  search_query: string
  page?: number
  page_size?: number
}
