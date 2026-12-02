import { useEffect, useState } from 'react'
import { listJobsApi } from '@/services/jobGenerationApi'
import {
  acceptModificationProposalApi,
  createModificationProposalApi,
  evaluateRemoteEligibilityApi,
  listJobModificationsApi,
  listRemoteEligibilityApi,
  rejectModificationProposalApi,
} from '@/services/jobModificationApi'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type { JobRecord } from '@/types/jobGeneration'
import type {
  JobModificationProposal,
  RemoteEligibilityEvaluation,
} from '@/types/jobModification'

const MODIFICATION_TYPES = [
  'DESCRIPTION_OPTIMIZATION',
  'TITLE_OPTIMIZATION',
  'ONSITE_TO_HYBRID',
  'ONSITE_TO_REMOTE',
  'HYBRID_TO_REMOTE',
  'REMOTE_TO_HYBRID',
  'HYBRID_TO_ONSITE',
  'REMOTE_TO_ONSITE',
]

export function JobModificationsPage() {
  const user = useAuthStore((s) => s.user)
  const canCreate = hasPermission(user, ['jobs.modifications.create'])
  const canAccept = hasPermission(user, ['jobs.modifications.accept'])
  const canReject = hasPermission(user, ['jobs.modifications.reject'])

  const [jobs, setJobs] = useState<JobRecord[]>([])
  const [selectedJobId, setSelectedJobId] = useState('')
  const [proposalType, setProposalType] = useState('DESCRIPTION_OPTIMIZATION')
  const [targetArrangement, setTargetArrangement] = useState('HYBRID')
  const [companyPolicyPermits, setCompanyPolicyPermits] = useState<
    'unknown' | 'yes' | 'no'
  >('unknown')
  const [instructions, setInstructions] = useState('')
  const [rejectReason, setRejectReason] = useState('')

  const [proposals, setProposals] = useState<JobModificationProposal[]>([])
  const [selectedProposal, setSelectedProposal] =
    useState<JobModificationProposal | null>(null)
  const [remoteEval, setRemoteEval] = useState<RemoteEligibilityEvaluation | null>(
    null,
  )

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  useEffect(() => {
    listJobsApi({ limit: 50, offset: 0 })
      .then((res) => {
        setJobs(res.items)
        if (res.items.length > 0 && !selectedJobId) {
          setSelectedJobId(res.items[0].id)
        }
      })
      .catch(() => setError('Failed to load jobs.'))
  }, [])

  async function loadJobModifications(jobId: string) {
    try {
      const [props, evals] = await Promise.all([
        listJobModificationsApi(jobId),
        listRemoteEligibilityApi(jobId),
      ])
      setProposals(props)
      setSelectedProposal(props[0] || null)
      setRemoteEval(evals[0] || null)
    } catch {
      setError('Failed to load modification history.')
    }
  }

  useEffect(() => {
    if (!selectedJobId) return
    void loadJobModifications(selectedJobId)
  }, [selectedJobId])

  const selectedJob = jobs.find((j) => j.id === selectedJobId) || null
  const policyBool =
    companyPolicyPermits === 'yes'
      ? true
      : companyPolicyPermits === 'no'
        ? false
        : null

  async function handleEvaluateRemote() {
    if (!selectedJobId) return
    setError(null)
    setMessage(null)
    try {
      const res = await evaluateRemoteEligibilityApi(selectedJobId, {
        target_work_arrangement: targetArrangement,
        company_policy_permits: policyBool,
      })
      setRemoteEval(res)
    } catch {
      setError('Remote eligibility evaluation failed.')
    }
  }

  async function handleCreateProposal(e: React.FormEvent) {
    e.preventDefault()
    if (!selectedJobId) return
    setLoading(true)
    setError(null)
    setMessage(null)
    try {
      const res = await createModificationProposalApi(selectedJobId, {
        proposal_type: proposalType,
        instructions: instructions.trim() || undefined,
        target_work_arrangement: targetArrangement,
        company_policy_permits_target: policyBool,
      })
      setMessage(
        `Created proposal (${res.proposal.status}). Accepting creates an unapproved draft version requiring Phase 8 review.`,
      )
      await loadJobModifications(selectedJobId)
    } catch {
      setError('Failed to generate AI modification proposal.')
    } finally {
      setLoading(false)
    }
  }

  async function handleAccept() {
    if (!selectedProposal) return
    setError(null)
    try {
      const res = await acceptModificationProposalApi(
        selectedProposal.id,
        'Accepted into editable version',
      )
      setMessage(
        `Created new immutable version v${res.new_version_number} (${res.job_status}). Submit to Phase 8 Approval before publishing.`,
      )
      await loadJobModifications(selectedJobId)
    } catch {
      setError('Failed to accept proposal.')
    }
  }

  async function handleReject() {
    if (!selectedProposal || !rejectReason.trim()) {
      setError('A rejection reason is required.')
      return
    }
    setError(null)
    try {
      await rejectModificationProposalApi(selectedProposal.id, rejectReason.trim())
      setMessage('Proposal rejected.')
      setRejectReason('')
      await loadJobModifications(selectedJobId)
    } catch {
      setError('Failed to reject proposal.')
    }
  }

  const comparison = selectedProposal?.proposed_changes?.comparison
  const material = selectedProposal?.proposed_changes?.material_change_summary

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          AI Job Modification & Remote/Hybrid Conversion
        </h1>
        <p className="text-sm text-slate-600">
          Optimize job descriptions or evaluate evidence-based remote/hybrid
          conversions. Accepted proposals create new immutable versions routed
          through Phase 8 approval.
        </p>
      </div>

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
        <form
          onSubmit={handleCreateProposal}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-5"
        >
          <h2 className="text-base font-semibold text-slate-900">
            1. Request Modification / Conversion
          </h2>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Select Existing Job
            </label>
            <select
              aria-label="Select Existing Job"
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title} (v{j.current_version_number} · {j.work_arrangement})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Modification Type
            </label>
            <select
              aria-label="Modification Type"
              value={proposalType}
              onChange={(e) => setProposalType(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {MODIFICATION_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Target Arrangement
              </label>
              <select
                aria-label="Target Arrangement"
                value={targetArrangement}
                onChange={(e) => setTargetArrangement(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="ONSITE">ONSITE</option>
                <option value="HYBRID">HYBRID</option>
                <option value="REMOTE">REMOTE</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Company Policy Permits
              </label>
              <select
                aria-label="Company Policy Permits"
                value={companyPolicyPermits}
                onChange={(e) =>
                  setCompanyPolicyPermits(
                    e.target.value as 'unknown' | 'yes' | 'no',
                  )
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="unknown">Unknown / Unconfirmed</option>
                <option value="yes">Confirmed by Company</option>
                <option value="no">Prohibited by Policy</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700">
              Optimization Instructions
            </label>
            <textarea
              rows={3}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g. Improve clarity and section structure without changing employment terms."
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!selectedJobId}
              onClick={() => void handleEvaluateRemote()}
              className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Evaluate Remote Eligibility
            </button>
            {canCreate && (
              <button
                type="submit"
                disabled={loading || !selectedJobId}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {loading ? 'Generating...' : 'Generate Modification Proposal'}
              </button>
            )}
          </div>

          {remoteEval && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-900">
                  Remote Eligibility ({remoteEval.target_work_arrangement})
                </span>
                <span className="rounded-full bg-slate-200 px-2.5 py-0.5 font-semibold text-slate-800">
                  {remoteEval.result}
                </span>
              </div>
              {remoteEval.blocking_reasons.length > 0 && (
                <div className="text-red-700">
                  Blocking: {remoteEval.blocking_reasons.join(', ')}
                </div>
              )}
              {remoteEval.missing_information.length > 0 && (
                <div className="text-amber-700">
                  Missing Info: {remoteEval.missing_information.join(', ')}
                </div>
              )}
            </div>
          )}
        </form>

        <div className="space-y-4 lg:col-span-7">
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">
                2. Version Comparison & Proposal Review
              </h2>
              {selectedProposal && (
                <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                  {selectedProposal.status}
                </span>
              )}
            </div>

            {!selectedProposal ? (
              <p className="text-sm text-slate-500">
                {selectedJob
                  ? 'Generate or select a modification proposal to inspect side-by-side changes.'
                  : 'Select a job to begin.'}
              </p>
            ) : (
              <div className="space-y-4">
                {material && (
                  <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
                    Change Classification:{' '}
                    <span className="font-semibold">
                      {material.is_material ? 'MATERIAL CHANGE' : 'STYLISTIC ONLY'}
                    </span>{' '}
                    ({(material.categories || []).join(', ')})
                  </div>
                )}

                {comparison && (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
                    <div className="rounded-lg border border-slate-200 p-3 space-y-1">
                      <div className="font-semibold text-slate-500">ORIGINAL</div>
                      <div className="font-medium text-slate-900">
                        {comparison.original_title} ({comparison.original_work_arrangement})
                      </div>
                      <p className="text-slate-600">{comparison.original_description}</p>
                    </div>
                    <div className="rounded-lg border border-indigo-200 bg-indigo-50/30 p-3 space-y-1">
                      <div className="font-semibold text-indigo-700">PROPOSED</div>
                      <div className="font-medium text-slate-900">
                        {comparison.modified_title} ({comparison.modified_work_arrangement})
                      </div>
                      <p className="text-slate-600">{comparison.modified_description}</p>
                    </div>
                  </div>
                )}

                {(canAccept || canReject) &&
                  !['ACCEPTED_FOR_EDITING', 'REJECTED', 'CANCELLED'].includes(
                    selectedProposal.status,
                  ) && (
                    <div className="space-y-2 border-t border-slate-200 pt-3">
                      <input
                        type="text"
                        placeholder="Rejection reason (required if rejecting)..."
                        value={rejectReason}
                        onChange={(e) => setRejectReason(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        {canAccept && (
                          <button
                            type="button"
                            onClick={() => void handleAccept()}
                            className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-700"
                          >
                            Accept into New Editable Version
                          </button>
                        )}
                        {canReject && (
                          <button
                            type="button"
                            onClick={() => void handleReject()}
                            className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs font-medium text-red-700 hover:bg-red-100"
                          >
                            Reject Proposal
                          </button>
                        )}
                      </div>
                    </div>
                  )}
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
            <h2 className="text-base font-semibold text-slate-900">
              3. Modification History ({proposals.length})
            </h2>
            <div className="divide-y divide-slate-100">
              {proposals.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setSelectedProposal(p)}
                  className="flex w-full items-center justify-between py-2 text-left text-xs hover:bg-slate-50"
                >
                  <span>
                    {p.proposal_type} ({p.original_work_arrangement} →{' '}
                    {p.proposed_work_arrangement})
                  </span>
                  <span className="font-medium text-slate-700">{p.status}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
