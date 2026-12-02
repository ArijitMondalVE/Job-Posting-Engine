import { useEffect, useState } from 'react'

import { PageLoader, SkeletonCard } from '@/components/common/Loaders'
import {
  acknowledgeAlertApi,
  fetchAIAnalyticsApi,
  fetchModificationAnalyticsApi,
  fetchPlatformOverviewApi,
  fetchPublishingAnalyticsApi,
  fetchSystemHealthApi,
  generateReportApi,
  listAlertsApi,
  listReportsApi,
  resolveAlertApi,
} from '@/services/analyticsApi'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type {
  AIAnalytics,
  ModificationAnalytics,
  PlatformOverviewMetrics,
  PublishingAnalytics,
  ReportExecution,
  SystemAlert,
  SystemHealthStatus,
} from '@/types/analytics'

const REPORT_TYPES = [
  'COMPANY_PERFORMANCE',
  'JOB_GENERATION',
  'JOB_PUBLISHING',
  'AI_QUALITY',
  'JOB_MODIFICATION',
  'REMOTE_ELIGIBILITY',
  'AUTOMATION_EXECUTION',
]

export function AnalyticsPage() {
  const user = useAuthStore((s) => s.user)
  const canManageAlerts = hasPermission(user, ['analytics.alerts.manage'])
  const canCreateReports = hasPermission(user, ['analytics.reports.create'])

  const [tab, setTab] = useState<'overview' | 'health' | 'alerts' | 'reports'>(
    'overview',
  )
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [reportType, setReportType] = useState('COMPANY_PERFORMANCE')

  const [overview, setOverview] = useState<PlatformOverviewMetrics | null>(null)
  const [publishing, setPublishing] = useState<PublishingAnalytics | null>(null)
  const [aiStats, setAiStats] = useState<AIAnalytics | null>(null)
  const [modStats, setModStats] = useState<ModificationAnalytics | null>(null)
  const [health, setHealth] = useState<SystemHealthStatus | null>(null)
  const [alerts, setAlerts] = useState<SystemAlert[]>([])
  const [reports, setReports] = useState<ReportExecution[]>([])

  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function loadDashboard() {
    setIsLoading(true)
    setError(null)
    try {
      const [ov, pub, ai, mod, hlth, alts, reps] = await Promise.all([
        fetchPlatformOverviewApi({
          date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
          date_to: dateTo ? new Date(dateTo).toISOString() : undefined,
        }),
        fetchPublishingAnalyticsApi().catch(() => null),
        fetchAIAnalyticsApi().catch(() => null),
        fetchModificationAnalyticsApi().catch(() => null),
        fetchSystemHealthApi().catch(() => null),
        listAlertsApi().catch(() => []),
        listReportsApi().catch(() => []),
      ])
      setOverview(ov)
      setPublishing(pub)
      setAiStats(ai)
      setModStats(mod)
      setHealth(hlth)
      setAlerts(alts)
      setReports(reps)
    } catch {
      setError('Failed to load analytics and monitoring data.')
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void loadDashboard()
  }, [])

  async function handleGenerateReport() {
    setError(null)
    try {
      const rep = await generateReportApi({ report_type: reportType })
      setMessage(`Generated ${rep.report_type} CSV report (${rep.row_count} rows).`)
      const updated = await listReportsApi()
      setReports(updated)
    } catch {
      setError('Failed to generate report.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">
            Analytics & Monitoring Center
          </h1>
          <p className="text-sm text-slate-600">
            Authoritative business KPIs, system health, operational alerts, and
            exportable reports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            aria-label="Date From"
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <input
            aria-label="Date To"
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
          <button
            type="button"
            onClick={() => void loadDashboard()}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Apply Filters
          </button>
        </div>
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

      <div className="flex gap-2 border-b border-slate-200 pb-2">
        {(['overview', 'health', 'alerts', 'reports'] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize ${
              tab === t
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {isLoading && !overview && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
          <PageLoader label="Loading analytics & monitoring..." sublabel="Aggregating authoritative platform metrics" />
        </div>
      )}

      {tab === 'overview' && overview && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Companies (Paid / Total)</div>
              <div className="text-xl font-semibold text-slate-900">
                {overview.active_paid_clients} / {overview.total_registered_companies}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Jobs Generated</div>
              <div className="text-xl font-semibold text-slate-900">
                {overview.total_jobs_generated}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Confirmed Published</div>
              <div className="text-xl font-semibold text-emerald-700">
                {overview.confirmed_published_jobs}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="text-xs text-slate-500">Avg AI Quality Score</div>
              <div className="text-xl font-semibold text-indigo-700">
                {overview.average_ai_quality_score ?? 'N/A'}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {publishing && (
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2 text-xs">
                <h2 className="text-sm font-semibold text-slate-900">
                  Publishing & Reconciliation Breakdown
                </h2>
                <div>Confirmed Published: {publishing.confirmed_published}</div>
                <div>Failed: {publishing.failed}</div>
                <div>
                  Unknown (Reconciliation Backlog):{' '}
                  {publishing.unknown_reconciliation_backlog}
                </div>
                <div>
                  Confirmation Rate:{' '}
                  {publishing.publishing_confirmation_rate !== null
                    ? `${Math.round(publishing.publishing_confirmation_rate * 100)}%`
                    : 'N/A'}
                </div>
              </div>
            )}

            {aiStats && modStats && (
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2 text-xs">
                <h2 className="text-sm font-semibold text-slate-900">
                  AI Quality & Remote/Hybrid Eligibility
                </h2>
                <div>
                  Evaluated Versions: {aiStats.evaluated_versions_count} (85–100:{' '}
                  {aiStats.quality_distribution['85_100'] ?? 0})
                </div>
                <div>
                  Remote Eligibility — Eligible: {modStats.remote_eligible},
                  Ineligible: {modStats.remote_ineligible}, Insufficient Info:{' '}
                  {modStats.remote_insufficient_information}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'health' && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-sm">
          <h2 className="text-base font-semibold text-slate-900">
            System Health Status
          </h2>
          {!health ? (
            <p className="text-slate-500">System health unavailable.</p>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Overall</div>
                <div className="font-semibold text-slate-900">
                  {health.overall_status}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Database</div>
                <div className="font-semibold text-slate-900">
                  {health.database.status}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Redis</div>
                <div className="font-semibold text-slate-900">
                  {health.redis.status}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="text-slate-500">Queues / Leases</div>
                <div className="font-semibold text-slate-900">
                  {health.queues.status} ({health.queues.expired_worker_leases}{' '}
                  expired)
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'alerts' && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            Operational Alerts ({alerts.length})
          </h2>
          {alerts.map((a) => (
            <div
              key={a.id}
              className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 py-2 text-xs"
            >
              <div>
                <div className="font-semibold text-slate-900">
                  [{a.severity}] {a.title} (x{a.occurrence_count})
                </div>
                <div className="text-slate-500">
                  Status: {a.status} · {a.description}
                </div>
              </div>
              {canManageAlerts && a.status !== 'RESOLVED' && (
                <div className="flex gap-2">
                  {a.status === 'OPEN' && (
                    <button
                      type="button"
                      onClick={() => void acknowledgeAlertApi(a.id).then(loadDashboard)}
                      className="rounded border border-amber-300 px-2.5 py-1 text-amber-800"
                    >
                      Acknowledge
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void resolveAlertApi(a.id).then(loadDashboard)}
                    className="rounded border border-emerald-300 px-2.5 py-1 text-emerald-700"
                  >
                    Resolve
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'reports' && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-slate-900">
              Analytical Reports & CSV Exports
            </h2>
            {canCreateReports && (
              <div className="flex gap-2">
                <select
                  aria-label="Report Type"
                  value={reportType}
                  onChange={(e) => setReportType(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                >
                  {REPORT_TYPES.map((rt) => (
                    <option key={rt} value={rt}>
                      {rt}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => void handleGenerateReport()}
                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white"
                >
                  Generate Report
                </button>
              </div>
            )}
          </div>
          <div className="divide-y divide-slate-100">
            {reports.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between py-2 text-xs"
              >
                <span>
                  {r.report_type} ({r.row_count} rows) · {r.status}
                </span>
                <a
                  href={`/api/v1/reports/${r.id}/download`}
                  className="font-medium text-indigo-600 hover:underline"
                >
                  Download CSV
                </a>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
