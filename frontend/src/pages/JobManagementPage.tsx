import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { archiveJobApi, listJobsApi, validateJobApi } from '@/services/jobGenerationApi'
import type { JobRecord } from '@/types/jobGeneration'

export function JobManagementPage() {
  const [jobs, setJobs] = useState<JobRecord[]>([])
  const [total, setTotal] = useState(0)
  const [statusFilter, setStatusFilter] = useState('')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function loadJobs() {
    setLoading(true)
    setError(null)
    try {
      const res = await listJobsApi({
        status: statusFilter || undefined,
        search: search.trim() || undefined,
        limit: 25,
        offset: 0,
      })
      setJobs(res.items)
      setTotal(res.total)
    } catch {
      setError('Failed to load jobs.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadJobs()
  }, [statusFilter])

  async function handleValidate(jobId: string) {
    try {
      await validateJobApi(jobId)
      await loadJobs()
    } catch {
      setError('Failed to validate job.')
    }
  }

  async function handleArchive(jobId: string) {
    try {
      await archiveJobApi(jobId)
      await loadJobs()
    } catch {
      setError('Failed to archive job.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Job Management</h1>
          <p className="text-sm text-slate-600">
            Review AI-drafted and validated internal job records ({total} total).
            Indeed publishing is disabled in Phase 7.
          </p>
        </div>
        <Link
          to="/ai-editor"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          New AI Job Draft
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4">
        <input
          type="text"
          placeholder="Search job title..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
        />
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="DRAFT">DRAFT</option>
          <option value="GENERATED">GENERATED</option>
          <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
          <option value="VALIDATED">VALIDATED</option>
          <option value="REJECTED">REJECTED</option>
          <option value="ARCHIVED">ARCHIVED</option>
        </select>
        <button
          type="button"
          onClick={() => void loadJobs()}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Search
        </button>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
            <tr>
              <th className="px-4 py-3">Title</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Location</th>
              <th className="px-4 py-3">Version</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading && jobs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  Loading jobs...
                </td>
              </tr>
            ) : jobs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No jobs found. Create one in the AI Job Editor.
                </td>
              </tr>
            ) : (
              jobs.map((job) => (
                <tr key={job.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {job.title}
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {job.employment_type} · {job.work_arrangement}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{job.location}</td>
                  <td className="px-4 py-3 text-slate-600">
                    v{job.current_version_number}
                  </td>
                  <td className="px-4 py-3">
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                      {job.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    <Link
                      to={`/ai-editor?jobId=${job.id}`}
                      className="text-xs font-medium text-indigo-600 hover:underline"
                    >
                      Open
                    </Link>
                    {job.status !== 'ARCHIVED' && (
                      <>
                        <button
                          type="button"
                          onClick={() => void handleValidate(job.id)}
                          className="text-xs font-medium text-emerald-600 hover:underline"
                        >
                          Validate
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleArchive(job.id)}
                          className="text-xs font-medium text-red-600 hover:underline"
                        >
                          Archive
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
