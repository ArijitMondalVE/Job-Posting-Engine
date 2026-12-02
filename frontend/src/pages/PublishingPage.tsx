import { useEffect, useState } from 'react'

import { Spinner } from '@/components/common/Loaders'
import { listJobsApi } from '@/services/jobGenerationApi'
import {
  createPublishingRequestApi,
  evaluatePublishingEligibilityApi,
  expireJobApi,
  fetchIndeedXmlFeedApi,
  getJobPublishingStatusApi,
  listPublishingRequestsApi,
  reconcilePublishingRequestApi,
} from '@/services/publishingApi'
import type { JobRecord } from '@/types/jobGeneration'
import type {
  JobPublishingRequestRecord,
  JobPublishingStatusResponse,
  PublishingEligibilityRecord,
} from '@/types/publishing'

export function PublishingPage() {
  const [jobs, setJobs] = useState<JobRecord[]>([])
  const [selectedJobId, setSelectedJobId] = useState('')
  const [targetProvider, setTargetProvider] = useState<'mock' | 'indeed'>('mock')
  const [eligibility, setEligibility] = useState<PublishingEligibilityRecord | null>(
    null,
  )
  const [pubStatus, setPubStatus] = useState<JobPublishingStatusResponse | null>(null)
  const [requests, setRequests] = useState<JobPublishingRequestRecord[]>([])
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [previewReq, setPreviewReq] = useState<JobPublishingRequestRecord | null>(null)
  const [loading, setLoading] = useState(false)
  const [isPublishing, setIsPublishing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function loadWorkspace() {
    setLoading(true)
    setError(null)
    try {
      const [jobsRes, reqRes] = await Promise.all([
        listJobsApi({ limit: 50, offset: 0 }),
        listPublishingRequestsApi({ limit: 25, offset: 0 }),
      ])
      setJobs(jobsRes.items)
      setRequests(reqRes.items)
      if (jobsRes.items.length > 0 && !selectedJobId) {
        setSelectedJobId(jobsRes.items[0].id)
      }
    } catch {
      setError('Failed to load publishing workspace.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadWorkspace()
  }, [])

  useEffect(() => {
    if (!selectedJobId) return
    getJobPublishingStatusApi(selectedJobId)
      .then(setPubStatus)
      .catch(() => setPubStatus(null))
  }, [selectedJobId])

  const selectedJob = jobs.find((j) => j.id === selectedJobId) || null

  async function handleCheckEligibility() {
    if (!selectedJobId) return
    setError(null)
    setMessage(null)
    try {
      const evalRes = await evaluatePublishingEligibilityApi(selectedJobId, {
        target_provider: targetProvider,
      })
      setEligibility(evalRes)
    } catch {
      setError('Failed to evaluate publishing eligibility.')
    }
  }

  async function handleConfirmPublish() {
    if (!selectedJobId) return
    setError(null)
    setMessage(null)
    setConfirmOpen(false)
    setIsPublishing(true)
    try {
      const res = await createPublishingRequestApi(selectedJobId, {
        confirmed_by_user: true,
        provider: targetProvider,
      })
      const envLabel =
        res.publishing_request.environment === 'mock'
          ? 'Mock Environment (not posted to Indeed)'
          : res.publishing_request.environment
      const jobTitle = selectedJob?.title || 'Job'
      if (res.publishing_request.request_status === 'PUBLISHED') {
        setMessage(`Successfully published "${jobTitle}" [${envLabel}].`)
      } else {
        setMessage(
          `Publishing request ${res.publishing_request.request_status} [${envLabel}].`,
        )
      }
      await loadWorkspace()
      const updatedStatus = await getJobPublishingStatusApi(selectedJobId)
      setPubStatus(updatedStatus)
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Publishing request blocked or failed.'
      setError(typeof detail === 'string' ? detail : 'Publishing request blocked or failed.')
    } finally {
      setIsPublishing(false)
    }
  }

  async function handleReconcile(requestId: string) {
    setError(null)
    try {
      const updated = await reconcilePublishingRequestApi(requestId)
      setMessage(`Reconciliation result: ${updated.request_status}.`)
      await loadWorkspace()
    } catch {
      setError('Reconciliation failed.')
    }
  }

  async function handleExpire() {
    if (!selectedJobId) return
    setError(null)
    try {
      const res = await expireJobApi(selectedJobId, 'Expired via Publishing Workspace')
      setMessage(`Job expiration status: ${res.request_status}.`)
      await loadWorkspace()
    } catch {
      setError('Expiration failed.')
    }
  }

  async function handleDownloadXmlFeed() {
    setError(null)
    setMessage(null)
    try {
      const xml = await fetchIndeedXmlFeedApi()
      const blob = new Blob([xml], { type: 'application/xml' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'indeed-feed.xml'
      a.click()
      URL.revokeObjectURL(url)
      setMessage('Downloaded Indeed-compatible XML feed (indeed-feed.xml).')
    } catch {
      setError('Failed to export Indeed XML feed.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            Controlled Publishing Workspace
          </h1>
          <p className="text-sm text-slate-600">
            Evaluate company, Indeed partner, and exact-version eligibility before
            submitting explicit user-confirmed publishing requests. Mock results never
            represent live Indeed postings.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleDownloadXmlFeed()}
          className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-xs hover:bg-slate-50"
        >
          Export Indeed XML Feed
        </button>
      </div>

      {isPublishing && (
        <div
          role="status"
          className="flex items-center gap-3 rounded-lg border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm font-medium text-indigo-800"
        >
          <Spinner size="sm" />
          <span>Publishing job and updating status...</span>
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {message}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5">
          <h2 className="text-base font-semibold text-slate-900">
            1. Target Job & Environment
          </h2>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Select Job
            </label>
            <select
              aria-label="Select Job"
              value={selectedJobId}
              onChange={(e) => {
                setSelectedJobId(e.target.value)
                setEligibility(null)
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title} (v{j.current_version_number} · {j.status})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Target Provider Mode
            </label>
            <select
              aria-label="Target Provider Mode"
              value={targetProvider}
              onChange={(e) =>
                setTargetProvider(e.target.value as 'mock' | 'indeed')
              }
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="mock">Mock Provider (Offline Simulation)</option>
              <option value="indeed">Indeed Job Sync (Production-Gated)</option>
            </select>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!selectedJobId || loading}
              onClick={() => void handleCheckEligibility()}
              className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Check Eligibility
            </button>
            <button
              type="button"
              disabled={!selectedJobId || loading || isPublishing}
              onClick={() => setConfirmOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {isPublishing ? (
                <>
                  <Spinner size="sm" className="border-white/30 border-t-white" />
                  <span>Publishing...</span>
                </>
              ) : (
                'Request Publishing'
              )}
            </button>
            {selectedJob?.status === 'PUBLISHED' && (
              <button
                type="button"
                onClick={() => void handleExpire()}
                className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs font-medium text-red-700 hover:bg-red-100"
              >
                Expire Posting
              </button>
            )}
          </div>

          {eligibility && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-900">
                  Eligibility Outcome
                </span>
                <span className="rounded-full bg-slate-200 px-2.5 py-0.5 font-semibold text-slate-800">
                  {eligibility.outcome}
                </span>
              </div>
              {eligibility.failure_reasons.length > 0 && (
                <ul className="list-disc pl-4 text-red-700">
                  {eligibility.failure_reasons.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              )}
              {eligibility.remediation_actions.length > 0 && (
                <ul className="list-disc pl-4 text-slate-600">
                  {eligibility.remediation_actions.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-7">
          <h2 className="text-base font-semibold text-slate-900">
            2. Publishing Status & History
          </h2>

          {pubStatus && (
            <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
              Current Job Status:{' '}
              <span className="font-semibold">{pubStatus.job_status}</span> ·
              Version v{pubStatus.current_version_number}
              {pubStatus.latest_request && (
                <span>
                  {' '}
                  · Latest Request: {pubStatus.latest_request.request_status} (
                  {pubStatus.latest_request.environment.toUpperCase()})
                </span>
              )}
            </div>
          )}

          <div className="divide-y divide-slate-100">
            {requests.length === 0 ? (
              <p className="py-4 text-sm text-slate-500">
                No publishing requests created yet.
              </p>
            ) : (
              requests.map((req) => (
                <div
                  key={req.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-900">
                      {req.operation} · {req.provider.toUpperCase()} [
                      {req.environment.toUpperCase()}]
                    </div>
                    <div className="text-slate-500">
                      Status: {req.request_status}
                      {req.provider === 'mock' && req.request_status === 'PUBLISHED'
                        ? ' (Simulated Mock Result — Not on Indeed)'
                        : ''}
                      {req.error_message_safe ? ` · ${req.error_message_safe}` : ''}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {req.request_status === 'PUBLISHED' && (
                      <button
                        type="button"
                        onClick={() => setPreviewReq(req)}
                        className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1 font-medium text-indigo-700 hover:bg-indigo-100"
                      >
                        Preview Listing
                      </button>
                    )}
                    {req.request_status === 'PUBLISH_STATUS_UNKNOWN' && (
                      <button
                        type="button"
                        onClick={() => void handleReconcile(req.id)}
                        className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1 font-medium text-amber-800 hover:bg-amber-100"
                      >
                        Reconcile Outcome
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {confirmOpen && selectedJob && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="w-full max-w-md rounded-xl bg-white p-6 space-y-4 shadow-xl">
            <h3 className="text-lg font-semibold text-slate-900">
              Confirm Publishing Request
            </h3>
            <div className="space-y-1 text-sm text-slate-700">
              <p>Job: {selectedJob.title}</p>
              <p>Version: v{selectedJob.current_version_number}</p>
              <p>
                Provider / Environment:{' '}
                {targetProvider === 'mock'
                  ? 'MOCK (Offline Simulation)'
                  : 'INDEED (Production-Gated)'}
              </p>
              {eligibility && <p>Eligibility: {eligibility.outcome}</p>}
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleConfirmPublish()}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700"
              >
                Confirm & Submit
              </button>
            </div>
          </div>
        </div>
      )}

      {previewReq && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="w-full max-w-lg rounded-xl bg-white p-6 space-y-4 shadow-xl">
            <div className="flex items-center justify-between border-b pb-3">
              <div>
                <span className="inline-block rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                  Demo / {previewReq.provider.toUpperCase()} Career-Site Preview
                </span>
                <h3 className="mt-1 text-lg font-semibold text-slate-900">
                  {jobs.find((j) => j.id === previewReq.job_id)?.title || 'Published Job Listing'}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setPreviewReq(null)}
                className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700"
              >
                Close
              </button>
            </div>
            <div className="space-y-2 text-xs text-slate-600">
              <div>
                <span className="font-semibold text-slate-800">Reference ID:</span>{' '}
                <span className="font-mono">{previewReq.id}</span>
              </div>
              <div>
                <span className="font-semibold text-slate-800">Location:</span>{' '}
                {jobs.find((j) => j.id === previewReq.job_id)?.location || 'Not specified'} ·{' '}
                {jobs.find((j) => j.id === previewReq.job_id)?.work_arrangement || 'ONSITE'}
              </div>
              <div>
                <span className="font-semibold text-slate-800">Employment Type:</span>{' '}
                {jobs.find((j) => j.id === previewReq.job_id)?.employment_type || 'FULL_TIME'}
              </div>
              <p className="rounded-lg bg-slate-50 p-3 text-slate-700 leading-relaxed">
                This listing is exported in the standard Indeed XML Feed format (`/api/v1/publishing/indeed-feed.xml`) and simulated via the {previewReq.provider.toUpperCase()} adapter without live Indeed ATS partner credentials.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
