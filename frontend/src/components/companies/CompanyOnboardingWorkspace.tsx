import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Circle, FileText, ShieldCheck, X } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  activateCompanyApi,
  completeOnboardingApi,
  createDocumentAccessUrlApi,
  createRepresentativeApi,
  fetchAuthorizationsApi,
  fetchAuthorizationTemplateApi,
  fetchCompanyAuditLogsApi,
  fetchConsentsApi,
  fetchDocumentsApi,
  fetchOnboardingApi,
  fetchRepresentativesApi,
  fetchVerificationHistoryApi,
  requestAuthorizationApi,
  reviewAuthorizationApi,
  reviewDocumentApi,
  reviewRepresentativeApi,
  reviewVerificationApi,
  revokeAuthorizationApi,
  startVerificationApi,
  uploadDocumentApi,
  withdrawConsentApi,
} from '@/services/onboardingApi'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type { CompanyDetail } from '@/types/company'

type TabKey =
  | 'overview'
  | 'verification'
  | 'representatives'
  | 'documents'
  | 'authorization'
  | 'onboarding'
  | 'audit'

interface Props {
  company: CompanyDetail
  onClose: () => void
}

export function CompanyOnboardingWorkspace({ company, onClose }: Props) {
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)

  const canVerify = hasPermission(user, ['companies.verify'])
  const canReviewVerification = hasPermission(user, ['companies.verification.review'])
  const canManageReps = hasPermission(user, ['companies.representatives.manage'])
  const canReviewAuth = hasPermission(user, ['companies.authorization.review'])
  const canRequestAuth = hasPermission(user, ['companies.authorization.request'])
  const canRevokeAuth = hasPermission(user, ['companies.authorization.revoke'])
  const canUploadDoc = hasPermission(user, ['companies.documents.upload'])
  const canReviewDoc = hasPermission(user, ['companies.documents.review'])
  const canManageOnboarding = hasPermission(user, ['companies.onboarding.manage'])
  const canActivate = hasPermission(user, ['companies.activate'])

  const [tab, setTab] = useState<TabKey>('overview')
  const [error, setError] = useState<string | null>(null)
  const [reviewReason, setReviewReason] = useState('')

  // Representative form state
  const [repName, setRepName] = useState('')
  const [repEmail, setRepEmail] = useState('')
  const [repTitle, setRepTitle] = useState('')
  const [repType, setRepType] = useState('DIRECTOR')

  // Document upload state
  const [docType, setDocType] = useState('CERTIFICATE_OF_INCORPORATION')
  const [docFile, setDocFile] = useState<File | null>(null)

  // Authorization request state (no scopes preselected)
  const [selectedRepId, setSelectedRepId] = useState('')
  const [selectedScopes, setSelectedScopes] = useState<string[]>([])
  const [consentAccepted, setConsentAccepted] = useState(false)

  const verificationsQuery = useQuery({
    queryKey: ['company-verifications', company.id],
    queryFn: () => fetchVerificationHistoryApi(company.id),
  })
  const repsQuery = useQuery({
    queryKey: ['company-reps', company.id],
    queryFn: () => fetchRepresentativesApi(company.id),
  })
  const docsQuery = useQuery({
    queryKey: ['company-docs', company.id],
    queryFn: () => fetchDocumentsApi(company.id),
  })
  const templateQuery = useQuery({
    queryKey: ['company-auth-template', company.id],
    queryFn: () => fetchAuthorizationTemplateApi(company.id),
  })
  const authsQuery = useQuery({
    queryKey: ['company-auths', company.id],
    queryFn: () => fetchAuthorizationsApi(company.id),
  })
  const consentsQuery = useQuery({
    queryKey: ['company-consents', company.id],
    queryFn: () => fetchConsentsApi(company.id),
  })
  const onboardingQuery = useQuery({
    queryKey: ['company-onboarding', company.id],
    queryFn: () => fetchOnboardingApi(company.id),
  })
  const auditQuery = useQuery({
    queryKey: ['company-audit', company.id],
    queryFn: () => fetchCompanyAuditLogsApi(company.id),
    enabled: tab === 'audit',
  })

  function invalidateAll() {
    setError(null)
    queryClient.invalidateQueries({ queryKey: ['companies'] })
    queryClient.invalidateQueries({ queryKey: ['companies-overview'] })
    queryClient.invalidateQueries({ queryKey: ['company-detail', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-verifications', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-reps', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-docs', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-auths', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-consents', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-onboarding', company.id] })
    queryClient.invalidateQueries({ queryKey: ['company-audit', company.id] })
  }

  function onErr(err: unknown) {
    const detail =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      'Operation failed.'
    setError(detail)
  }

  const startVerifMut = useMutation({
    mutationFn: () => startVerificationApi(company.id),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const reviewVerifMut = useMutation({
    mutationFn: (args: { id: string; decision: 'VERIFIED' | 'FAILED'; reason: string }) =>
      reviewVerificationApi(company.id, args.id, args.decision, args.reason),
    onSuccess: () => {
      setReviewReason('')
      invalidateAll()
    },
    onError: onErr,
  })

  const addRepMut = useMutation({
    mutationFn: () =>
      createRepresentativeApi(company.id, {
        full_name: repName,
        business_email: repEmail,
        job_title: repTitle,
        representative_type: repType,
      }),
    onSuccess: () => {
      setRepName('')
      setRepEmail('')
      setRepTitle('')
      invalidateAll()
    },
    onError: onErr,
  })

  const reviewRepMut = useMutation({
    mutationFn: (args: { id: string; decision: 'APPROVED' | 'REJECTED' }) =>
      reviewRepresentativeApi(company.id, args.id, args.decision, reviewReason || 'Reviewed by operator'),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const uploadDocMut = useMutation({
    mutationFn: () => uploadDocumentApi(company.id, docType, docFile!),
    onSuccess: () => {
      setDocFile(null)
      invalidateAll()
    },
    onError: onErr,
  })

  const reviewDocMut = useMutation({
    mutationFn: (args: { id: string; decision: 'ACCEPTED' | 'REJECTED' }) =>
      reviewDocumentApi(
        company.id,
        args.id,
        args.decision,
        args.decision === 'REJECTED' ? reviewReason || 'Document rejected' : undefined,
      ),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const requestAuthMut = useMutation({
    mutationFn: () =>
      requestAuthorizationApi(company.id, {
        representative_id: selectedRepId,
        selected_scopes: selectedScopes,
        consent_accepted: consentAccepted,
        consent_version: templateQuery.data?.version || '2026-12.v1',
      }),
    onSuccess: () => {
      setSelectedScopes([])
      setConsentAccepted(false)
      invalidateAll()
    },
    onError: onErr,
  })

  const reviewAuthMut = useMutation({
    mutationFn: (args: { id: string; decision: 'APPROVED' | 'REJECTED' }) =>
      reviewAuthorizationApi(
        company.id,
        args.id,
        args.decision,
        reviewReason || `Authorization ${args.decision.toLowerCase()}`,
      ),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const revokeAuthMut = useMutation({
    mutationFn: (authId: string) =>
      revokeAuthorizationApi(company.id, authId, reviewReason || 'Revoked by authorized user'),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const withdrawConsentMut = useMutation({
    mutationFn: (consentId: string) =>
      withdrawConsentApi(company.id, consentId, reviewReason || 'Consent withdrawn by representative'),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const completeOnboardingMut = useMutation({
    mutationFn: () => completeOnboardingApi(company.id, reviewReason || 'Checklist verified'),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  const activateMut = useMutation({
    mutationFn: () =>
      activateCompanyApi(company.id, true, reviewReason || 'Commercial activation confirmed'),
    onSuccess: invalidateAll,
    onError: onErr,
  })

  function toggleScope(code: string) {
    setSelectedScopes((prev) =>
      prev.includes(code) ? prev.filter((s) => s !== code) : [...prev, code],
    )
  }

  const tabs: { key: TabKey; label: string }[] = [
    { key: 'overview', label: 'Overview & Registry' },
    { key: 'verification', label: 'Verification' },
    { key: 'representatives', label: 'Representatives' },
    { key: 'documents', label: 'Documents' },
    { key: 'authorization', label: 'Authorization & Consent' },
    { key: 'onboarding', label: 'Onboarding' },
    { key: 'audit', label: 'Audit Timeline' },
  ]

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between">
        <div>
          <div className="flex items-center gap-2">
            <CardTitle>{company.legal_name}</CardTitle>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-800">
              {company.lifecycle_status || 'DISCOVERED'}
            </span>
          </div>
          <CardDescription>
            Reg: {company.registration_number} · {company.country_code} · Source: {company.source_name}
          </CardDescription>
        </div>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close company details">
          <X className="h-4 w-4" />
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {error && (
          <div role="alert" className="rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive">
            {error}
          </div>
        )}

        <div className="flex flex-wrap gap-1 border-b pb-2">
          {tabs.map((t) => (
            <Button
              key={t.key}
              variant={tab === t.key ? 'default' : 'ghost'}
              size="sm"
              onClick={() => setTab(t.key)}
            >
              {t.label}
            </Button>
          ))}
        </div>

        {tab === 'overview' && (
          <div className="grid gap-4 text-sm md:grid-cols-2">
            <div className="space-y-1.5">
              <div><span className="font-medium">Registry Status:</span> {company.company_status}</div>
              <div><span className="font-medium">Type:</span> {company.company_type || '—'}</div>
              <div><span className="font-medium">Registered Address:</span> {company.registered_address || '—'}</div>
              <div><span className="font-medium">Incorporation Date:</span> {company.incorporation_date || '—'}</div>
            </div>
            <div className="space-y-1.5">
              <div><span className="font-medium">Source Reference:</span> {company.source_reference}</div>
              <div><span className="font-medium">Industry Code:</span> {company.industry_code || '—'}</div>
              <div><span className="font-medium">Provenance Snapshots:</span> {company.provenance_records.length}</div>
            </div>
          </div>
        )}

        {tab === 'verification' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-muted-foreground">
                Verify stored company data against the commercial register or record manual review.
              </p>
              {canVerify && (
                <Button size="sm" onClick={() => startVerifMut.mutate()} disabled={startVerifMut.isPending}>
                  <ShieldCheck className="mr-1.5 h-4 w-4" />
                  {startVerifMut.isPending ? 'Checking...' : 'Run Registry Verification'}
                </Button>
              )}
            </div>

            {canReviewVerification && (
              <input
                type="text"
                placeholder="Review reason (required for manual approve/reject)..."
                value={reviewReason}
                onChange={(e) => setReviewReason(e.target.value)}
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
              />
            )}

            <div className="space-y-2">
              {verificationsQuery.data?.map((v) => (
                <div key={v.id} className="rounded-md border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{v.verification_reference} · {v.verification_status}</span>
                    {canReviewVerification && v.verification_status === 'REQUIRES_REVIEW' && (
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            reviewVerifMut.mutate({
                              id: v.id,
                              decision: 'VERIFIED',
                              reason: reviewReason || 'Verified by operator',
                            })
                          }
                        >
                          Approve Verification
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() =>
                            reviewVerifMut.mutate({
                              id: v.id,
                              decision: 'FAILED',
                              reason: reviewReason || 'Rejected by operator',
                            })
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    )}
                  </div>
                  <div className="mt-1 text-xs text-muted-foreground">{v.verification_notes}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'representatives' && (
          <div className="space-y-4">
            {canManageReps && (
              <div className="grid gap-2 rounded-md border p-3 md:grid-cols-5">
                <input
                  placeholder="Full name"
                  value={repName}
                  onChange={(e) => setRepName(e.target.value)}
                  className="h-9 rounded-md border px-2 text-sm"
                />
                <input
                  placeholder="Business email"
                  value={repEmail}
                  onChange={(e) => setRepEmail(e.target.value)}
                  className="h-9 rounded-md border px-2 text-sm"
                />
                <input
                  placeholder="Job title"
                  value={repTitle}
                  onChange={(e) => setRepTitle(e.target.value)}
                  className="h-9 rounded-md border px-2 text-sm"
                />
                <select
                  value={repType}
                  onChange={(e) => setRepType(e.target.value)}
                  className="h-9 rounded-md border px-2 text-sm"
                >
                  <option value="DIRECTOR">DIRECTOR</option>
                  <option value="COMPANY_SECRETARY">COMPANY_SECRETARY</option>
                  <option value="AUTHORIZED_EMPLOYEE">AUTHORIZED_EMPLOYEE</option>
                  <option value="LEGAL_REPRESENTATIVE">LEGAL_REPRESENTATIVE</option>
                </select>
                <Button size="sm" onClick={() => addRepMut.mutate()} disabled={addRepMut.isPending}>
                  Add Representative
                </Button>
              </div>
            )}

            <div className="space-y-2">
              {repsQuery.data?.map((r) => (
                <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm">
                  <div>
                    <div className="font-medium">{r.full_name} ({r.representative_type})</div>
                    <div className="text-xs text-muted-foreground">
                      {r.job_title} · {r.business_email} · Authority: {r.authority_verification_status}
                    </div>
                  </div>
                  {canReviewAuth && r.authority_verification_status === 'PENDING' && (
                    <div className="flex gap-2">
                      <Button size="sm" variant="outline" onClick={() => reviewRepMut.mutate({ id: r.id, decision: 'APPROVED' })}>
                        Approve Authority
                      </Button>
                      <Button size="sm" variant="destructive" onClick={() => reviewRepMut.mutate({ id: r.id, decision: 'REJECTED' })}>
                        Reject
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'documents' && (
          <div className="space-y-4">
            {canUploadDoc && (
              <div className="flex flex-wrap items-center gap-2 rounded-md border p-3">
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="h-9 rounded-md border px-2 text-sm"
                >
                  <option value="CERTIFICATE_OF_INCORPORATION">CERTIFICATE_OF_INCORPORATION</option>
                  <option value="LETTER_OF_AUTHORITY">LETTER_OF_AUTHORITY</option>
                  <option value="DIRECTOR_AUTHORIZATION">DIRECTOR_AUTHORIZATION</option>
                  <option value="REGISTERED_ADDRESS_PROOF">REGISTERED_ADDRESS_PROOF</option>
                </select>
                <input
                  type="file"
                  aria-label="Document file"
                  onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                  className="text-sm"
                />
                <Button
                  size="sm"
                  disabled={!docFile || uploadDocMut.isPending}
                  onClick={() => uploadDocMut.mutate()}
                >
                  Upload Document
                </Button>
              </div>
            )}

            <div className="space-y-2">
              {docsQuery.data?.map((d) => (
                <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-muted-foreground" />
                    <div>
                      <div className="font-medium">{d.original_filename}</div>
                      <div className="text-xs text-muted-foreground">
                        {d.document_type} · {d.document_status} · {(d.file_size / 1024).toFixed(1)} KB
                      </div>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        const res = await createDocumentAccessUrlApi(company.id, d.id)
                        window.open(res.access_url, '_blank', 'noopener,noreferrer')
                      }}
                    >
                      Signed Link
                    </Button>
                    {canReviewDoc && d.document_status === 'UPLOADED' && (
                      <>
                        <Button size="sm" variant="outline" onClick={() => reviewDocMut.mutate({ id: d.id, decision: 'ACCEPTED' })}>
                          Accept
                        </Button>
                        <Button size="sm" variant="destructive" onClick={() => reviewDocMut.mutate({ id: d.id, decision: 'REJECTED' })}>
                          Reject
                        </Button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'authorization' && (
          <div className="space-y-4">
            {canRequestAuth && templateQuery.data && (
              <div className="space-y-3 rounded-md border p-4">
                <div className="text-xs font-medium text-amber-700">
                  {templateQuery.data.legal_notice} (Version {templateQuery.data.version})
                </div>
                <select
                  aria-label="Select approved representative"
                  value={selectedRepId}
                  onChange={(e) => setSelectedRepId(e.target.value)}
                  className="h-9 w-full rounded-md border px-2 text-sm"
                >
                  <option value="">Select approved representative...</option>
                  {repsQuery.data
                    ?.filter((r) => r.authority_verification_status === 'APPROVED')
                    .map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.full_name} ({r.representative_type})
                      </option>
                    ))}
                </select>

                <div className="grid gap-2 md:grid-cols-2">
                  {templateQuery.data.scopes.map((scope) => (
                    <label key={scope.scope_code} className="flex items-start gap-2 rounded border p-2 text-xs">
                      <input
                        type="checkbox"
                        checked={selectedScopes.includes(scope.scope_code)}
                        onChange={() => toggleScope(scope.scope_code)}
                        className="mt-0.5"
                      />
                      <div>
                        <div className="font-medium">{scope.title}</div>
                        <div className="text-muted-foreground">{scope.description}</div>
                      </div>
                    </label>
                  ))}
                </div>

                <label className="flex items-start gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={consentAccepted}
                    onChange={(e) => setConsentAccepted(e.target.checked)}
                    className="mt-0.5"
                  />
                  <span>{templateQuery.data.consent_text}</span>
                </label>

                <Button
                  size="sm"
                  disabled={!selectedRepId || selectedScopes.length === 0 || !consentAccepted || requestAuthMut.isPending}
                  onClick={() => requestAuthMut.mutate()}
                >
                  Submit Authorization Request
                </Button>
              </div>
            )}

            <div className="space-y-2">
              {authsQuery.data?.map((a) => (
                <div key={a.id} className="rounded-md border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{a.authorization_reference} · {a.authorization_status}</span>
                    <div className="flex gap-2">
                      {canReviewAuth && a.authorization_status === 'PENDING' && (
                        <>
                          <Button size="sm" variant="outline" onClick={() => reviewAuthMut.mutate({ id: a.id, decision: 'APPROVED' })}>
                            Approve
                          </Button>
                          <Button size="sm" variant="destructive" onClick={() => reviewAuthMut.mutate({ id: a.id, decision: 'REJECTED' })}>
                            Reject
                          </Button>
                        </>
                      )}
                      {canRevokeAuth && a.authorization_status === 'APPROVED' && (
                        <Button size="sm" variant="destructive" onClick={() => revokeAuthMut.mutate(a.id)}>
                          Revoke
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {a.scopes.map((s) => (
                      <span
                        key={s.id}
                        className={`rounded px-2 py-0.5 text-[11px] ${s.is_granted ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}`}
                      >
                        {s.scope_code}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {consentsQuery.data && consentsQuery.data.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-sm font-semibold">Consent History</h4>
                {consentsQuery.data.map((c) => (
                  <div key={c.id} className="flex items-center justify-between rounded-md border p-2.5 text-xs">
                    <div>
                      <span className="font-medium">{c.consent_version}</span> · {c.consent_status}
                    </div>
                    {canRevokeAuth && c.consent_status === 'ACCEPTED' && (
                      <Button size="sm" variant="outline" onClick={() => withdrawConsentMut.mutate(c.id)}>
                        Withdraw Consent
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === 'onboarding' && onboardingQuery.data && (
          <div className="space-y-4">
            <div className="text-sm">
              <span className="font-medium">Reference:</span> {onboardingQuery.data.onboarding_reference} ·{' '}
              <span className="font-medium">Status:</span> {onboardingQuery.data.onboarding_status}
            </div>
            <div className="space-y-2">
              {Object.entries(onboardingQuery.data.checklist_json).map(([key, done]) => (
                <div key={key} className="flex items-center gap-2 text-sm">
                  {done ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  ) : (
                    <Circle className="h-4 w-4 text-muted-foreground" />
                  )}
                  <span className="capitalize">{key.replace(/_/g, ' ')}</span>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              {canManageOnboarding && company.lifecycle_status === 'AUTHORIZED' && (
                <Button size="sm" onClick={() => completeOnboardingMut.mutate()}>
                  Complete Onboarding
                </Button>
              )}
              {canActivate && company.lifecycle_status === 'ONBOARDED' && (
                <Button size="sm" variant="outline" onClick={() => activateMut.mutate()}>
                  Confirm Commercial Activation
                </Button>
              )}
            </div>
          </div>
        )}

        {tab === 'audit' && (
          <div className="space-y-2">
            {auditQuery.data?.map((entry) => (
              <div key={entry.id} className="rounded-md border p-2.5 text-xs">
                <div className="font-medium">{entry.action}</div>
                <div className="text-muted-foreground">
                  {new Date(entry.timestamp).toLocaleString()} · {entry.resource_type}
                </div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
