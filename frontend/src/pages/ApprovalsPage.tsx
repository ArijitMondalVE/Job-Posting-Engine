import { useEffect, useState } from 'react'
import { getJobDetailApi } from '@/services/jobGenerationApi'
import {
  approveApprovalApi,
  getApprovalHistoryApi,
  listApprovalsApi,
  rejectApprovalApi,
  requestChangesApprovalApi,
} from '@/services/publishingApi'
import { useAuthStore } from '@/store/authStore'
import type { JobDetailResponse } from '@/types/jobGeneration'
import type {
  JobApprovalActionRecord,
  JobApprovalRecord,
} from '@/types/publishing'

export function ApprovalsPage() {
  const user = useAuthStore((s) => s.user)
  const [approvals, setApprovals] = useState<JobApprovalRecord[]>([])
  const [statusFilter, setStatusFilter] = useState('')
  const [selectedApproval, setSelectedApproval] = useState<JobApprovalRecord | null>(
    null,
  )
  const [jobDetail, setJobDetail] = useState<JobDetailResponse | null>(null)
  const [history, setHistory] = useState<JobApprovalActionRecord[]>([])
  const [comment, setComment] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function loadApprovals() {
    setLoading(true)
    setError(null)
    try {
      const res = await listApprovalsApi({
        status: statusFilter || undefined,
        limit: 25,
        offset: 0,
      })
      setApprovals(res.items)
      if (res.items.length > 0 && !selectedApproval) {
        void selectApproval(res.items[0])
      }
    } catch {
      setError('Failed to load approval inbox.')
    } finally {
      setLoading(false)
    }
  }

  async function selectApproval(approval: JobApprovalRecord) {
    setSelectedApproval(approval)
    setComment('')
    try {
      const [detail, actions] = await Promise.all([
        getJobDetailApi(approval.job_id),
        getApprovalHistoryApi(approval.id),
      ])
      setJobDetail(detail)
      setHistory(actions)
    } catch {
      setError('Failed to load approval details.')
    }
  }

  useEffect(() => {
    void loadApprovals()
  }, [statusFilter])

  const isSelfSubmission =
    Boolean(user && selectedApproval && selectedApproval.submitted_by === user.id)

  async function handleApprove() {
    if (!selectedApproval) return
    setError(null)
    setMessage(null)
    try {
      const updated = await approveApprovalApi(
        selectedApproval.id,
        comment.trim() || undefined,
      )
      setMessage('Approved exact job version. Ready for separate publishing review.')
      await selectApproval(updated)
      await loadApprovals()
    } catch {
      setError('Approval failed. Check separation-of-duties or reviewer permissions.')
    }
  }

  async function handleReject() {
    if (!selectedApproval || !comment.trim()) {
      setError('A rejection reason is required.')
      return
    }
    setError(null)
    try {
      const updated = await rejectApprovalApi(selectedApproval.id, comment.trim())
      setMessage('Job version rejected.')
      await selectApproval(updated)
      await loadApprovals()
    } catch {
      setError('Rejection failed.')
    }
  }

  async function handleRequestChanges() {
    if (!selectedApproval || !comment.trim()) {
      setError('A comment is required when requesting changes.')
      return
    }
    setError(null)
    try {
      const updated = await requestChangesApprovalApi(
        selectedApproval.id,
        comment.trim(),
      )
      setMessage('Changes requested; a new version may be edited and resubmitted.')
      await selectApproval(updated)
      await loadApprovals()
    } catch {
      setError('Request-changes action failed.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Approval Inbox</h1>
          <p className="text-sm text-slate-600">
            Human review and immutable version approval. Approval does not
            automatically publish jobs.
          </p>
        </div>
        <select
          aria-label="Approval Status Filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="PENDING_APPROVAL">PENDING_APPROVAL</option>
          <option value="APPROVED">APPROVED</option>
          <option value="REJECTED">REJECTED</option>
          <option value="CHANGES_REQUESTED">CHANGES_REQUESTED</option>
          <option value="WITHDRAWN">WITHDRAWN</option>
        </select>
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
        <div className="rounded-xl border border-slate-200 bg-white lg:col-span-5">
          <div className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-900">
            Submissions ({approvals.length})
          </div>
          <div className="divide-y divide-slate-100">
            {loading && approvals.length === 0 ? (
              <div className="p-4 text-sm text-slate-500">Loading approvals...</div>
            ) : approvals.length === 0 ? (
              <div className="p-4 text-sm text-slate-500">
                No approval requests match this filter.
              </div>
            ) : (
              approvals.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => void selectApproval(a)}
                  className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${
                    selectedApproval?.id === a.id ? 'bg-indigo-50/60' : ''
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-900">
                      Job {a.job_id.slice(0, 8)}
                    </span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {a.approval_status}
                    </span>
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    Quality: {a.quality_score_snapshot}/100 · Version{' '}
                    {a.job_version_id.slice(0, 8)}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-7">
          {!selectedApproval ? (
            <p className="text-sm text-slate-500">
              Select an approval submission to review its exact immutable version.
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">
                    {jobDetail?.job.title || `Job ${selectedApproval.job_id}`}
                  </h2>
                  <p className="text-xs text-slate-500">
                    Exact Version ID: {selectedApproval.job_version_id} · Quality{' '}
                    {selectedApproval.quality_score_snapshot}/100
                  </p>
                </div>
                <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
                  {selectedApproval.approval_status}
                </span>
              </div>

              {isSelfSubmission && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
                  Separation of duties: You submitted this version and cannot
                  approve your own submission.
                </div>
              )}

              {jobDetail && (
                <div className="space-y-2 rounded-lg bg-slate-50 p-4 text-sm text-slate-700">
                  <p className="font-medium text-slate-900">Summary</p>
                  <p>{jobDetail.job.structured_data.summary}</p>
                  <p className="text-xs text-slate-500">
                    Location: {jobDetail.job.location} ·{' '}
                    {jobDetail.job.employment_type} ·{' '}
                    {jobDetail.job.work_arrangement}
                  </p>
                </div>
              )}

              {selectedApproval.approval_status === 'PENDING_APPROVAL' && (
                <div className="space-y-3 border-t border-slate-200 pt-4">
                  <label className="block text-xs font-medium text-slate-700">
                    Reviewer Comment (required for Reject / Request Changes)
                  </label>
                  <textarea
                    rows={3}
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Add review notes or rejection reason..."
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={isSelfSubmission}
                      onClick={() => void handleApprove()}
                      className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Approve Version
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleRequestChanges()}
                      className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-800 hover:bg-amber-100"
                    >
                      Request Changes
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleReject()}
                      className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs font-medium text-red-700 hover:bg-red-100"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              )}

              <div className="border-t border-slate-200 pt-4">
                <h3 className="text-xs font-semibold uppercase text-slate-500">
                  Append-Only Approval History
                </h3>
                <div className="mt-2 space-y-1.5">
                  {history.map((h) => (
                    <div
                      key={h.id}
                      className="flex items-center justify-between text-xs text-slate-600"
                    >
                      <span>
                        {h.action} ({h.previous_status} → {h.new_status})
                        {h.comment ? ` — ${h.comment}` : ''}
                      </span>
                      <span>{new Date(h.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
