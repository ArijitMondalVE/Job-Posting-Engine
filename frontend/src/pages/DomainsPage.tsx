import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Globe, Mail, RefreshCw, ShieldAlert } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { fetchCompanies } from '@/services/companyApi'
import {
  approveChangePlanApi,
  checkOwnershipApi,
  configureEmailApi,
  connectDnsProviderApi,
  createDomainApi,
  executeChangePlanApi,
  fetchChangePlansApi,
  fetchDnsRecordsApi,
  fetchDomainsApi,
  fetchEmailConfigsApi,
  fetchProviderConnectionsApi,
  issueOwnershipChallengeApi,
  rollbackChangePlanApi,
  syncDnsApi,
  verifyEmailApi,
} from '@/services/domainApi'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type { OwnershipChallenge } from '@/types/domain'

export function DomainsPage() {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)

  const canCreateDomain = hasPermission(user, ['domains.create'])
  const canVerifyDomain = hasPermission(user, ['domains.verify'])
  const canConnectProvider = hasPermission(user, ['domains.connect_provider'])
  const canApprovePlan = hasPermission(user, ['dns.change_plan.approve'])
  const canExecutePlan = hasPermission(user, ['dns.change_plan.execute'])
  const canRollbackPlan = hasPermission(user, ['dns.change_plan.rollback'])
  const canManageEmail = hasPermission(user, ['email.configuration.manage'])

  const [selectedCompanyId, setSelectedCompanyId] = useState('')
  const [selectedDomainId, setSelectedDomainId] = useState('')
  const [newDomainName, setNewDomainName] = useState('')
  const [challenge, setChallenge] = useState<OwnershipChallenge | null>(null)
  const [dnsWarnings, setDnsWarnings] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)

  const companiesQuery = useQuery({
    queryKey: ['companies-for-domains'],
    queryFn: () => fetchCompanies({ page: 1, page_size: 50 }),
  })

  const activeCompanyId = selectedCompanyId || companiesQuery.data?.items[0]?.id || ''

  const domainsQuery = useQuery({
    queryKey: ['domains', activeCompanyId],
    queryFn: () => fetchDomainsApi(activeCompanyId),
    enabled: Boolean(activeCompanyId),
  })

  const activeDomainId = selectedDomainId || domainsQuery.data?.[0]?.id || ''

  const connectionsQuery = useQuery({
    queryKey: ['domain-connections', activeCompanyId, activeDomainId],
    queryFn: () => fetchProviderConnectionsApi(activeCompanyId, activeDomainId),
    enabled: Boolean(activeCompanyId && activeDomainId),
  })

  const dnsRecordsQuery = useQuery({
    queryKey: ['dns-records', activeCompanyId, activeDomainId],
    queryFn: () => fetchDnsRecordsApi(activeCompanyId, activeDomainId),
    enabled: Boolean(activeCompanyId && activeDomainId),
  })

  const plansQuery = useQuery({
    queryKey: ['dns-plans', activeCompanyId, activeDomainId],
    queryFn: () => fetchChangePlansApi(activeCompanyId, activeDomainId),
    enabled: Boolean(activeCompanyId && activeDomainId),
  })

  const emailQuery = useQuery({
    queryKey: ['email-configs', activeCompanyId, activeDomainId],
    queryFn: () => fetchEmailConfigsApi(activeCompanyId, activeDomainId),
    enabled: Boolean(activeCompanyId && activeDomainId),
  })

  function onErr(err: unknown) {
    const detail =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      'Operation failed.'
    setError(detail)
  }

  function invalidateDomainData() {
    setError(null)
    queryClient.invalidateQueries({ queryKey: ['domains', activeCompanyId] })
    queryClient.invalidateQueries({ queryKey: ['domain-connections', activeCompanyId, activeDomainId] })
    queryClient.invalidateQueries({ queryKey: ['dns-records', activeCompanyId, activeDomainId] })
    queryClient.invalidateQueries({ queryKey: ['dns-plans', activeCompanyId, activeDomainId] })
    queryClient.invalidateQueries({ queryKey: ['email-configs', activeCompanyId, activeDomainId] })
  }

  const addDomainMut = useMutation({
    mutationFn: () => createDomainApi(activeCompanyId, newDomainName),
    onSuccess: (created) => {
      setNewDomainName('')
      setSelectedDomainId(created.id)
      invalidateDomainData()
    },
    onError: onErr,
  })

  const issueChallengeMut = useMutation({
    mutationFn: () => issueOwnershipChallengeApi(activeCompanyId, activeDomainId),
    onSuccess: (c) => {
      setChallenge(c)
      invalidateDomainData()
    },
    onError: onErr,
  })

  const checkOwnershipMut = useMutation({
    mutationFn: () => checkOwnershipApi(activeCompanyId, activeDomainId),
    onSuccess: (c) => {
      setChallenge(c)
      invalidateDomainData()
    },
    onError: onErr,
  })

  const connectDnsMut = useMutation({
    mutationFn: () => connectDnsProviderApi(activeCompanyId, activeDomainId, 'mock_dns'),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const syncDnsMut = useMutation({
    mutationFn: () => syncDnsApi(activeCompanyId, activeDomainId),
    onSuccess: (res) => {
      setDnsWarnings(res.warnings)
      invalidateDomainData()
    },
    onError: onErr,
  })

  const approvePlanMut = useMutation({
    mutationFn: (planId: string) => approveChangePlanApi(activeCompanyId, activeDomainId, planId),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const executePlanMut = useMutation({
    mutationFn: (planId: string) => executeChangePlanApi(activeCompanyId, activeDomainId, planId),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const rollbackPlanMut = useMutation({
    mutationFn: (planId: string) => rollbackChangePlanApi(activeCompanyId, activeDomainId, planId),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const configureEmailMut = useMutation({
    mutationFn: () => configureEmailApi(activeCompanyId, activeDomainId),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const verifyEmailMut = useMutation({
    mutationFn: (configId: string) => verifyEmailApi(activeCompanyId, activeDomainId, configId),
    onSuccess: invalidateDomainData,
    onError: onErr,
  })

  const domains = domainsQuery.data ?? []
  const activeDomain = domains.find((d) => d.id === activeDomainId)
  const verifiedCount = domains.filter((d) => d.ownership_verification_status === 'VERIFIED').length
  const activeCount = domains.filter((d) => d.domain_status === 'ACTIVE').length
  const pendingPlans = (plansQuery.data ?? []).filter((p) => p.change_status === 'PENDING_APPROVAL').length

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Domains &amp; Infrastructure</h1>
          <p className="text-sm text-muted-foreground">
            Manage domain ownership verification, authorized DNS change plans, and email DNS setup.
          </p>
        </div>

        <select
          aria-label="Select Company"
          value={activeCompanyId}
          onChange={(e) => {
            setSelectedCompanyId(e.target.value)
            setSelectedDomainId('')
          }}
          className="h-10 rounded-md border border-input bg-background px-3 text-sm"
        >
          {(companiesQuery.data?.items ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.legal_name} ({c.lifecycle_status || 'DISCOVERED'})
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Overview cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Total Domains</CardDescription>
            <CardTitle className="text-2xl">{domains.length}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Ownership Verified</CardDescription>
            <CardTitle className="text-2xl">{verifiedCount}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Active Domains</CardDescription>
            <CardTitle className="text-2xl">{activeCount}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>DNS Plans Pending Approval</CardDescription>
            <CardTitle className="text-2xl">{pendingPlans}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      {/* Add domain */}
      {canCreateDomain && activeCompanyId && (
        <Card>
          <CardHeader>
            <CardTitle>Connect Domain</CardTitle>
            <CardDescription>
              Requires verified/authorized company with DOMAIN_MANAGEMENT scope.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (newDomainName.trim()) addDomainMut.mutate()
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                aria-label="Domain name"
                placeholder="example.co.uk"
                value={newDomainName}
                onChange={(e) => setNewDomainName(e.target.value)}
                className="h-10 flex-1 rounded-md border border-input bg-background px-3 text-sm"
              />
              <Button type="submit" disabled={addDomainMut.isPending}>
                <Globe className="mr-1.5 h-4 w-4" />
                Add Domain
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Domain selector & Ownership verification */}
      {domains.length > 0 && activeDomain && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Domain &amp; Ownership Verification</CardTitle>
              <CardDescription>
                {activeDomain.normalized_domain_name} · Status: {activeDomain.domain_status}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex flex-wrap gap-2">
                {domains.map((d) => (
                  <Button
                    key={d.id}
                    size="sm"
                    variant={d.id === activeDomain.id ? 'default' : 'outline'}
                    onClick={() => setSelectedDomainId(d.id)}
                  >
                    {d.normalized_domain_name}
                  </Button>
                ))}
              </div>

              <div>
                <span className="font-medium">Ownership:</span>{' '}
                {activeDomain.ownership_verification_status}
              </div>

              {challenge && (
                <div className="rounded-md border bg-muted/40 p-3 text-xs">
                  <div className="font-medium">Add DNS TXT Record:</div>
                  <div className="mt-1 font-mono break-all">{challenge.challenge_value}</div>
                </div>
              )}

              <div className="flex flex-wrap gap-2">
                {canVerifyDomain && (
                  <>
                    <Button size="sm" variant="outline" onClick={() => issueChallengeMut.mutate()}>
                      Issue TXT Challenge
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => checkOwnershipMut.mutate()}>
                      Check Verification
                    </Button>
                  </>
                )}
                {canConnectProvider && activeDomain.ownership_verification_status === 'VERIFIED' && (
                  <Button size="sm" onClick={() => connectDnsMut.mutate()}>
                    Connect DNS Provider
                  </Button>
                )}
              </div>

              {connectionsQuery.data && connectionsQuery.data.length > 0 && (
                <div className="text-xs text-muted-foreground">
                  Connected: {connectionsQuery.data.map((c) => `${c.provider_name} (${c.connection_status})`).join(', ')}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Business Email Configuration */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Business Email Configuration</CardTitle>
                <CardDescription>
                  Domain-level MX, SPF, DKIM &amp; DMARC setup (mailboxes deferred).
                </CardDescription>
              </div>
              {canManageEmail && (
                <Button size="sm" onClick={() => configureEmailMut.mutate()} className="gap-1.5">
                  <Mail className="h-4 w-4" />
                  Generate Email DNS Plan
                </Button>
              )}
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {(emailQuery.data ?? []).length === 0 ? (
                <p className="text-muted-foreground">No email configurations yet.</p>
              ) : (
                emailQuery.data?.map((cfg) => (
                  <div key={cfg.id} className="rounded-md border p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">
                        {cfg.email_provider} · {cfg.configuration_status}
                      </span>
                      {canManageEmail && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => verifyEmailMut.mutate(cfg.id)}
                        >
                          Verify Email DNS
                        </Button>
                      )}
                    </div>
                    <div className="mt-2 flex flex-wrap gap-3 text-xs">
                      <span>MX: {cfg.mx_verified ? 'Verified' : 'Pending'}</span>
                      <span>SPF: {cfg.spf_verified ? 'Verified' : 'Pending'}</span>
                      <span>DKIM: {cfg.dkim_verified ? 'Verified' : 'Pending'}</span>
                      <span>DMARC: {cfg.dmarc_verified ? 'Verified' : 'Pending'}</span>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* DNS Records & Change Plans */}
      {activeDomain && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>DNS Records ({dnsRecordsQuery.data?.length ?? 0})</CardTitle>
                <CardDescription>Synchronized records and conflict checks.</CardDescription>
              </div>
              <Button size="sm" variant="outline" onClick={() => syncDnsMut.mutate()} className="gap-1.5">
                <RefreshCw className="h-3.5 w-3.5" />
                Sync DNS
              </Button>
            </CardHeader>
            <CardContent className="space-y-3">
              {dnsWarnings.length > 0 && (
                <div className="rounded-md border border-amber-400 bg-amber-50 p-2.5 text-xs text-amber-800">
                  <ShieldAlert className="mr-1 inline h-4 w-4" />
                  {dnsWarnings.join('; ')}
                </div>
              )}
              {(dnsRecordsQuery.data ?? []).length === 0 ? (
                <p className="text-sm text-muted-foreground">No DNS records synced yet.</p>
              ) : (
                <div className="space-y-2 text-xs">
                  {dnsRecordsQuery.data?.map((rec) => (
                    <div key={rec.id} className="rounded border p-2">
                      <div className="font-mono font-medium">
                        {rec.record_type} {rec.record_name} → {rec.record_value}
                      </div>
                      <div className="text-muted-foreground">
                        TTL {rec.ttl} · {rec.managed_by_platform ? 'Platform Managed' : 'External'}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>DNS Change Plans ({plansQuery.data?.length ?? 0})</CardTitle>
              <CardDescription>All DNS mutations require explicit approval before execution.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(plansQuery.data ?? []).length === 0 ? (
                <p className="text-sm text-muted-foreground">No DNS change plans created yet.</p>
              ) : (
                plansQuery.data?.map((plan) => (
                  <div key={plan.id} className="rounded-md border p-3 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-medium">{plan.plan_reference}</span> · {plan.change_status}
                        <div className="text-xs text-muted-foreground">{plan.purpose}</div>
                      </div>
                      <div className="flex gap-1.5">
                        {canApprovePlan && plan.change_status === 'PENDING_APPROVAL' && (
                          <Button size="sm" variant="outline" onClick={() => approvePlanMut.mutate(plan.id)}>
                            Approve
                          </Button>
                        )}
                        {canExecutePlan && plan.change_status === 'APPROVED' && (
                          <Button size="sm" onClick={() => executePlanMut.mutate(plan.id)}>
                            <CheckCircle2 className="mr-1 h-3.5 w-3.5" />
                            Execute
                          </Button>
                        )}
                        {canRollbackPlan && plan.change_status === 'COMPLETED' && (
                          <Button size="sm" variant="destructive" onClick={() => rollbackPlanMut.mutate(plan.id)}>
                            Rollback
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}
