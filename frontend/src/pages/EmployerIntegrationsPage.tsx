import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { fetchCompanies } from '@/services/companyApi'
import {
  createEmployerMappingApi,
  evaluateEligibilityApi,
  fetchCareerSiteApi,
  fetchClientIntegrationApi,
  fetchEligibilityApi,
  fetchEmployerMappingApi,
  fetchPartnerConfigApi,
  fetchSubscriptionApi,
  fetchSyncEventsApi,
  optOutClientApi,
  reconcileSyncApi,
  requestClientIntegrationApi,
  runPartnerHealthCheckApi,
} from '@/services/indeedApi'
import { hasPermission, useAuthStore } from '@/store/authStore'

export function EmployerIntegrationsPage() {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)

  const canManageEmployers = hasPermission(user, ['indeed.employers.manage'])
  const canEvaluate = hasPermission(user, ['indeed.eligibility.evaluate'])
  const canManageIntegration = hasPermission(user, ['indeed.integration.manage'])
  const canOptOut = hasPermission(user, ['indeed.clients.opt_out'])
  const canReconcile = hasPermission(user, ['indeed.sync.reconcile'])

  const [selectedCompanyId, setSelectedCompanyId] = useState('')
  const [indeedEmployerId, setIndeedEmployerId] = useState('')
  const [employerDisplayName, setEmployerDisplayName] = useState('')
  const [employerType, setEmployerType] = useState('DIRECT_EMPLOYER')
  const [optOutReason, setOptOutReason] = useState('')
  const [healthBanner, setHealthBanner] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const partnerQuery = useQuery({
    queryKey: ['indeed-partner'],
    queryFn: fetchPartnerConfigApi,
  })

  const companiesQuery = useQuery({
    queryKey: ['companies-for-indeed'],
    queryFn: () => fetchCompanies({ page: 1, page_size: 50 }),
  })

  const activeCompanyId = selectedCompanyId || companiesQuery.data?.items[0]?.id || ''

  const mappingQuery = useQuery({
    queryKey: ['indeed-mapping', activeCompanyId],
    queryFn: () => fetchEmployerMappingApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const subscriptionQuery = useQuery({
    queryKey: ['indeed-subscription', activeCompanyId],
    queryFn: () => fetchSubscriptionApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const careerSiteQuery = useQuery({
    queryKey: ['indeed-career-site', activeCompanyId],
    queryFn: () => fetchCareerSiteApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const eligibilityQuery = useQuery({
    queryKey: ['indeed-eligibility', activeCompanyId],
    queryFn: () => fetchEligibilityApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const clientIntQuery = useQuery({
    queryKey: ['indeed-client-int', activeCompanyId],
    queryFn: () => fetchClientIntegrationApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const syncEventsQuery = useQuery({
    queryKey: ['indeed-sync-events', activeCompanyId],
    queryFn: () => fetchSyncEventsApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  function onErr(err: unknown) {
    const detail =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      'Operation failed.'
    setError(detail)
  }

  function invalidateIndeed() {
    setError(null)
    queryClient.invalidateQueries({ queryKey: ['indeed-partner'] })
    queryClient.invalidateQueries({ queryKey: ['indeed-mapping', activeCompanyId] })
    queryClient.invalidateQueries({ queryKey: ['indeed-eligibility', activeCompanyId] })
    queryClient.invalidateQueries({ queryKey: ['indeed-client-int', activeCompanyId] })
    queryClient.invalidateQueries({ queryKey: ['indeed-sync-events', activeCompanyId] })
  }

  const healthMut = useMutation({
    mutationFn: runPartnerHealthCheckApi,
    onSuccess: (res) => {
      setHealthBanner(
        `Health check: ${res.healthy ? 'Healthy' : 'Unavailable'} (${res.environment})`,
      )
      invalidateIndeed()
    },
    onError: onErr,
  })

  const mappingMut = useMutation({
    mutationFn: () =>
      createEmployerMappingApi(activeCompanyId, {
        indeed_employer_id: indeedEmployerId,
        employer_display_name: employerDisplayName,
        employer_type: employerType,
        approve: true,
      }),
    onSuccess: () => {
      setIndeedEmployerId('')
      setEmployerDisplayName('')
      invalidateIndeed()
    },
    onError: onErr,
  })

  const evalMut = useMutation({
    mutationFn: () => evaluateEligibilityApi(activeCompanyId),
    onSuccess: invalidateIndeed,
    onError: onErr,
  })

  const requestIntMut = useMutation({
    mutationFn: () => requestClientIntegrationApi(activeCompanyId),
    onSuccess: invalidateIndeed,
    onError: onErr,
  })

  const optOutMut = useMutation({
    mutationFn: () => optOutClientApi(activeCompanyId, optOutReason || 'Client requested opt-out'),
    onSuccess: () => {
      setOptOutReason('')
      invalidateIndeed()
    },
    onError: onErr,
  })

  const reconcileMut = useMutation({
    mutationFn: () => reconcileSyncApi(activeCompanyId),
    onSuccess: invalidateIndeed,
    onError: onErr,
  })

  const partner = partnerQuery.data

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Employer Integrations · Indeed ATS</h1>
          <p className="text-sm text-muted-foreground">
            Partner status, eligibility evaluation, employer mapping, and sync foundation.
          </p>
        </div>

        <Button
          size="sm"
          variant="outline"
          onClick={() => healthMut.mutate()}
          disabled={healthMut.isPending}
          className="gap-1.5"
        >
          <Activity className="h-4 w-4" />
          Partner Health Check
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {healthBanner && (
        <div className="rounded-md border border-emerald-500/40 bg-emerald-50 p-3 text-sm text-emerald-800">
          {healthBanner}
        </div>
      )}

      {/* Partner Dashboard */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Indeed ATS Partner Status</CardTitle>
              <CardDescription>
                Environment: <span className="font-semibold uppercase">{partner?.environment || 'sandbox'}</span> ·
                Production Publishing:{' '}
                <span className="font-semibold">
                  {partner?.production_publishing_enabled ? 'ENABLED' : 'DISABLED (Phase 6 Gate)'}
                </span>
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <div className="text-xs text-muted-foreground">Partner Status</div>
            <div className="font-medium">{partner?.partner_status || 'NOT_CONFIGURED'}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">Developer Agreement</div>
            <div className="font-medium">{partner?.developer_agreement_status || 'NOT_REQUESTED'}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">Job Sync Service</div>
            <div className="font-medium">{partner?.job_sync_service_status || 'NOT_REQUESTED'}</div>
          </div>
          <div>
            <div className="text-xs text-muted-foreground">Indeed Apply</div>
            <div className="font-medium">{partner?.indeed_apply_status || 'NOT_REQUESTED'}</div>
          </div>
        </CardContent>
      </Card>

      {/* Company selector */}
      <div className="flex items-center gap-3">
        <label htmlFor="indeed-company-select" className="text-sm font-medium">
          Client Company:
        </label>
        <select
          id="indeed-company-select"
          aria-label="Select Company"
          value={activeCompanyId}
          onChange={(e) => setSelectedCompanyId(e.target.value)}
          className="h-10 rounded-md border border-input bg-background px-3 text-sm"
        >
          {(companiesQuery.data?.items ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.legal_name} ({c.lifecycle_status || 'DISCOVERED'})
            </option>
          ))}
        </select>
      </div>

      {activeCompanyId && (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Eligibility & Client Integration */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Eligibility &amp; Client Status</CardTitle>
                <CardDescription>
                  Integration: {clientIntQuery.data?.integration_status || 'NOT_REQUESTED'} ·
                  Subscription: {subscriptionQuery.data?.subscription_status || 'NONE'}
                </CardDescription>
              </div>
              <div className="flex gap-2">
                {canEvaluate && (
                  <Button size="sm" variant="outline" onClick={() => evalMut.mutate()}>
                    Evaluate
                  </Button>
                )}
                {canManageIntegration && (
                  <Button size="sm" onClick={() => requestIntMut.mutate()}>
                    Request Activation
                  </Button>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {eligibilityQuery.data ? (
                <>
                  <div className="flex items-center gap-2 font-medium">
                    {eligibilityQuery.data.outcome === 'ELIGIBLE' ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <AlertTriangle className="h-4 w-4 text-amber-600" />
                    )}
                    Outcome: {eligibilityQuery.data.outcome} ({eligibilityQuery.data.policy_version})
                  </div>
                  {eligibilityQuery.data.failed_checks.length > 0 && (
                    <div className="text-xs text-destructive">
                      Failed: {eligibilityQuery.data.failed_checks.join(', ')}
                    </div>
                  )}
                  {eligibilityQuery.data.missing_requirements.length > 0 && (
                    <div className="text-xs text-amber-700">
                      Missing: {eligibilityQuery.data.missing_requirements.join(', ')}
                    </div>
                  )}
                </>
              ) : (
                <p className="text-muted-foreground">No eligibility evaluation recorded yet.</p>
              )}

              <div className="border-t pt-3 text-xs text-muted-foreground">
                Career Site: {careerSiteQuery.data?.career_site_status || 'NOT_CONFIGURED'}{' '}
                {careerSiteQuery.data?.career_site_url ? `(${careerSiteQuery.data.career_site_url})` : ''}
              </div>

              {canOptOut && (
                <div className="flex gap-2 border-t pt-3">
                  <input
                    type="text"
                    placeholder="Opt-out reason..."
                    value={optOutReason}
                    onChange={(e) => setOptOutReason(e.target.value)}
                    className="h-9 flex-1 rounded-md border px-2 text-sm"
                  />
                  <Button size="sm" variant="destructive" onClick={() => optOutMut.mutate()}>
                    Opt Out
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Employer Mapping & Sync */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Employer Mapping &amp; Sync</CardTitle>
                <CardDescription>
                  Mapped Indeed Employer: {mappingQuery.data?.indeed_employer_id || 'Not mapped'}
                </CardDescription>
              </div>
              {canReconcile && (
                <Button size="sm" variant="outline" onClick={() => reconcileMut.mutate()} className="gap-1.5">
                  <RefreshCw className="h-3.5 w-3.5" />
                  Reconcile
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {canManageEmployers && (
                <div className="grid gap-2 sm:grid-cols-2">
                  <input
                    placeholder="Indeed Employer ID"
                    value={indeedEmployerId}
                    onChange={(e) => setIndeedEmployerId(e.target.value)}
                    className="h-9 rounded-md border px-2 text-sm"
                  />
                  <input
                    placeholder="Employer Display Name"
                    value={employerDisplayName}
                    onChange={(e) => setEmployerDisplayName(e.target.value)}
                    className="h-9 rounded-md border px-2 text-sm"
                  />
                  <select
                    value={employerType}
                    onChange={(e) => setEmployerType(e.target.value)}
                    className="h-9 rounded-md border px-2 text-sm"
                  >
                    <option value="DIRECT_EMPLOYER">DIRECT_EMPLOYER</option>
                    <option value="STAFFING_AGENCY">STAFFING_AGENCY</option>
                  </select>
                  <Button
                    size="sm"
                    disabled={!indeedEmployerId || !employerDisplayName || mappingMut.isPending}
                    onClick={() => mappingMut.mutate()}
                  >
                    Save &amp; Approve Mapping
                  </Button>
                </div>
              )}

              <div className="space-y-1.5 border-t pt-3">
                <div className="text-xs font-medium text-muted-foreground">Recent Sync Events</div>
                {(syncEventsQuery.data ?? []).length === 0 ? (
                  <p className="text-xs text-muted-foreground">No sync events recorded.</p>
                ) : (
                  syncEventsQuery.data?.slice(0, 5).map((ev) => (
                    <div key={ev.id} className="flex justify-between rounded border p-2 text-xs">
                      <span>{ev.event_type}</span>
                      <span>{ev.event_status}</span>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}
