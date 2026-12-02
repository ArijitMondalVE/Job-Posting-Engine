import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Eye, RefreshCw, Search } from 'lucide-react'
import { useState } from 'react'

import { CompanyOnboardingWorkspace } from '@/components/companies/CompanyOnboardingWorkspace'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  discoverCompanies,
  exportCompaniesCsv,
  fetchCompanies,
  fetchCompanyDetail,
  fetchCompanyOverview,
  fetchDiscoveryJobs,
  fetchRegistrySources,
  refreshCompany,
} from '@/services/companyApi'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type { CompanyDetail } from '@/types/company'

function statusBadgeClass(status: string): string {
  const s = status.toLowerCase()
  if (s === 'active' || s === 'completed') return 'bg-emerald-100 text-emerald-800'
  if (s === 'dissolved' || s === 'failed') return 'bg-red-100 text-red-800'
  if (s === 'running' || s === 'pending' || s === 'partially_completed') {
    return 'bg-amber-100 text-amber-800'
  }
  return 'bg-slate-100 text-slate-800'
}

export function CompaniesPage() {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)

  const canDiscover = hasPermission(user, ['companies.discover'])
  const canRefresh = hasPermission(user, ['companies.refresh'])
  const canExport = hasPermission(user, ['companies.export'])
  const canReadSources = hasPermission(user, ['registry_sources.read'])

  const [countryCode, setCountryCode] = useState('GB')
  const [registrySource, setRegistrySource] = useState('companies_house')
  const [searchQuery, setSearchQuery] = useState('')
  const [filterSearch, setFilterSearch] = useState('')
  const [filterCountry, setFilterCountry] = useState('')
  const [filterLifecycle, setFilterLifecycle] = useState('')
  const [page, setPage] = useState(1)
  const pageSize = 10

  const [selectedCompanyId, setSelectedCompanyId] = useState<string | null>(null)
  const [showJobs, setShowJobs] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const overviewQuery = useQuery({
    queryKey: ['companies-overview'],
    queryFn: fetchCompanyOverview,
  })

  const sourcesQuery = useQuery({
    queryKey: ['registry-sources'],
    queryFn: fetchRegistrySources,
    enabled: canReadSources,
  })

  const companiesQuery = useQuery({
    queryKey: ['companies', page, filterSearch, filterCountry, filterLifecycle],
    queryFn: () =>
      fetchCompanies({
        page,
        page_size: pageSize,
        search: filterSearch || undefined,
        country_code: filterCountry || undefined,
        lifecycle_status: filterLifecycle || undefined,
      }),
  })

  const jobsQuery = useQuery({
    queryKey: ['discovery-jobs'],
    queryFn: fetchDiscoveryJobs,
    enabled: showJobs,
  })

  const detailQuery = useQuery({
    queryKey: ['company-detail', selectedCompanyId],
    queryFn: () => fetchCompanyDetail(selectedCompanyId!),
    enabled: Boolean(selectedCompanyId),
  })

  const discoverMutation = useMutation({
    mutationFn: discoverCompanies,
    onSuccess: () => {
      setActionError(null)
      setShowJobs(true)
      queryClient.invalidateQueries({ queryKey: ['companies'] })
      queryClient.invalidateQueries({ queryKey: ['companies-overview'] })
      queryClient.invalidateQueries({ queryKey: ['discovery-jobs'] })
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Discovery request failed.'
      setActionError(msg)
    },
  })

  const refreshMutation = useMutation({
    mutationFn: refreshCompany,
    onSuccess: (updated: CompanyDetail) => {
      setActionError(null)
      queryClient.invalidateQueries({ queryKey: ['companies'] })
      queryClient.setQueryData(['company-detail', updated.id], updated)
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Refresh failed.'
      setActionError(msg)
    },
  })

  const sources = sourcesQuery.data ?? []
  const filteredSources = sources.filter((s) => s.country_code === countryCode)

  function handleCountryChange(nextCountry: string) {
    setCountryCode(nextCountry)
    const match = sources.find((s) => s.country_code === nextCountry)
    if (match) setRegistrySource(match.code)
  }

  function handleDiscoverSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!searchQuery.trim()) return
    setFilterSearch(searchQuery.trim())
    setFilterCountry(countryCode)
    setPage(1)
    if (canDiscover) {
      discoverMutation.mutate({
        country_code: countryCode,
        registry_source: registrySource,
        search_query: searchQuery.trim(),
      })
    }
  }

  function handleClearFilters() {
    setSearchQuery('')
    setFilterSearch('')
    setFilterCountry('')
    setFilterLifecycle('')
    setPage(1)
  }

  async function handleExport() {
    try {
      const blob = await exportCompaniesCsv()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'companies_export.csv'
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setActionError('Unable to export CSV.')
    }
  }

  const total = companiesQuery.data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Companies</h1>
          <p className="text-sm text-muted-foreground">
            Commercial register discovery, normalized company records, and provenance tracking.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setShowJobs((prev) => !prev)}>
            {showJobs ? 'Hide Discovery History' : 'Discovery History'}
          </Button>
          {canExport && (
            <Button variant="outline" size="sm" onClick={handleExport} className="gap-1.5">
              <Download className="h-4 w-4" />
              Export CSV
            </Button>
          )}
        </div>
      </div>

      {actionError && (
        <div
          role="alert"
          className="rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive"
        >
          {actionError}
        </div>
      )}

      {/* 9.1 Overview cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Total Discovered Companies</CardDescription>
            <CardTitle className="text-2xl">
              {overviewQuery.data?.total_companies ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Active Registered</CardDescription>
            <CardTitle className="text-2xl">
              {overviewQuery.data?.active_companies ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Inactive / Dissolved</CardDescription>
            <CardTitle className="text-2xl">
              {overviewQuery.data?.inactive_companies ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Running Discovery Jobs</CardDescription>
            <CardTitle className="text-2xl">
              {overviewQuery.data?.running_discovery_jobs ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      {/* 9.2 Search & Discovery panel */}
      <Card>
        <CardHeader>
          <CardTitle>Commercial Register Search</CardTitle>
          <CardDescription>
            Search stored records or discover companies from configured official registers.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleDiscoverSubmit} className="grid gap-3 md:grid-cols-5">
            <select
              aria-label="Country"
              value={countryCode}
              onChange={(e) => handleCountryChange(e.target.value)}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="GB">United Kingdom (GB)</option>
              <option value="DE">Germany (DE)</option>
            </select>

            <select
              aria-label="Registry Source"
              value={registrySource}
              onChange={(e) => setRegistrySource(e.target.value)}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              {(filteredSources.length > 0 ? filteredSources : sources).map((src) => (
                <option key={src.code} value={src.code}>
                  {src.name}
                </option>
              ))}
              {sources.length === 0 && (
                <option value="companies_house">UK Companies House</option>
              )}
            </select>

            <select
              aria-label="Lifecycle Status"
              value={filterLifecycle}
              onChange={(e) => {
                setFilterLifecycle(e.target.value)
                setPage(1)
              }}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            >
              <option value="">All Lifecycle States</option>
              <option value="DISCOVERED">DISCOVERED</option>
              <option value="VERIFICATION_PENDING">VERIFICATION_PENDING</option>
              <option value="VERIFICATION_REQUIRES_REVIEW">VERIFICATION_REQUIRES_REVIEW</option>
              <option value="VERIFIED">VERIFIED</option>
              <option value="AUTHORIZATION_PENDING">AUTHORIZATION_PENDING</option>
              <option value="AUTHORIZED">AUTHORIZED</option>
              <option value="ONBOARDED">ONBOARDED</option>
              <option value="ACTIVE_PAID_CLIENT">ACTIVE_PAID_CLIENT</option>
              <option value="SUSPENDED">SUSPENDED</option>
              <option value="OPTED_OUT">OPTED_OUT</option>
            </select>

            <input
              type="text"
              aria-label="Company name or registration number"
              placeholder="Company name or reg. number..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
            />

            <div className="flex gap-2">
              <Button
                type="submit"
                disabled={discoverMutation.isPending}
                className="flex-1 gap-1.5"
              >
                <Search className="h-4 w-4" />
                {discoverMutation.isPending ? 'Searching...' : 'Search'}
              </Button>
              <Button type="button" variant="outline" onClick={handleClearFilters}>
                Clear
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 9.5 Discovery job history */}
      {showJobs && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Discovery Job History</CardTitle>
              <CardDescription>Recent commercial register discovery runs.</CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => jobsQuery.refetch()}
              className="gap-1.5"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Status
            </Button>
          </CardHeader>
          <CardContent>
            {jobsQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading discovery jobs...</p>
            ) : (jobsQuery.data?.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">No discovery jobs recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs text-muted-foreground">
                      <th className="py-2 pr-3">Query</th>
                      <th className="py-2 pr-3">Country / Registry</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3">Imported / Updated / Failed</th>
                      <th className="py-2">Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {jobsQuery.data?.map((job) => (
                      <tr key={job.id} className="border-b last:border-0">
                        <td className="py-2 pr-3 font-medium">{job.search_query}</td>
                        <td className="py-2 pr-3">
                          {job.country_code} · {job.registry_source_code}
                        </td>
                        <td className="py-2 pr-3">
                          <span
                            className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${statusBadgeClass(job.status)}`}
                          >
                            {job.status}
                          </span>
                        </td>
                        <td className="py-2 pr-3">
                          {job.imported_count} / {job.updated_count} / {job.failed_count}
                        </td>
                        <td className="py-2 text-xs text-muted-foreground">
                          {new Date(job.created_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* 9.3 Company results table */}
      <Card>
        <CardHeader>
          <CardTitle>Discovered Companies ({total})</CardTitle>
        </CardHeader>
        <CardContent>
          {companiesQuery.isLoading ? (
            <p className="text-sm text-muted-foreground">Loading companies...</p>
          ) : companiesQuery.isError ? (
            <p className="text-sm text-destructive">Failed to load companies.</p>
          ) : (companiesQuery.data?.items.length ?? 0) === 0 ? (
            <p className="text-sm text-muted-foreground">
              No discovered companies match the current filters.
            </p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs text-muted-foreground">
                      <th className="py-2 pr-3">Legal Name</th>
                      <th className="py-2 pr-3">Reg. Number</th>
                      <th className="py-2 pr-3">Country</th>
                      <th className="py-2 pr-3">Source</th>
                      <th className="py-2 pr-3">Registry Status</th>
                      <th className="py-2 pr-3">Lifecycle</th>
                      <th className="py-2 pr-3">Incorporated</th>
                      <th className="py-2 pr-3">Last Checked</th>
                      <th className="py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {companiesQuery.data?.items.map((company) => (
                      <tr key={company.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-3 font-medium">{company.legal_name}</td>
                        <td className="py-2.5 pr-3 font-mono text-xs">
                          {company.registration_number}
                        </td>
                        <td className="py-2.5 pr-3">{company.country_code}</td>
                        <td className="py-2.5 pr-3 text-xs">{company.source_name}</td>
                        <td className="py-2.5 pr-3">
                          <span
                            className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium capitalize ${statusBadgeClass(company.company_status)}`}
                          >
                            {company.company_status}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3 text-xs font-medium">
                          {company.lifecycle_status || 'DISCOVERED'}
                        </td>
                        <td className="py-2.5 pr-3 text-xs">
                          {company.incorporation_date || '—'}
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-muted-foreground">
                          {company.last_checked_at
                            ? new Date(company.last_checked_at).toLocaleDateString()
                            : '—'}
                        </td>
                        <td className="py-2.5 text-right">
                          <div className="flex justify-end gap-1">
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => setSelectedCompanyId(company.id)}
                              aria-label={`View ${company.legal_name}`}
                            >
                              <Eye className="h-4 w-4" />
                            </Button>
                            {canRefresh && (
                              <Button
                                variant="ghost"
                                size="sm"
                                disabled={refreshMutation.isPending}
                                onClick={() => refreshMutation.mutate(company.id)}
                                aria-label={`Refresh ${company.legal_name}`}
                              >
                                <RefreshCw className="h-4 w-4" />
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
                <span>
                  Page {page} of {totalPages}
                </span>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {/* 9.4 Company detail & onboarding workspace */}
      {selectedCompanyId && detailQuery.data && (
        <CompanyOnboardingWorkspace
          company={detailQuery.data}
          onClose={() => setSelectedCompanyId(null)}
        />
      )}
    </div>
  )
}
