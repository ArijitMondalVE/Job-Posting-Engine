import { useEffect, useState } from 'react'
import {
  activateWorkflowApi,
  approveWorkflowCheckpointApi,
  cancelExecutionApi,
  createWorkflowApi,
  executeWorkflowApi,
  fetchAutomationOverviewApi,
  getExecutionStepsApi,
  listExecutionsApi,
  listSchedulesApi,
  listWorkflowApprovalsApi,
  listWorkflowsApi,
  pauseExecutionApi,
  rejectWorkflowCheckpointApi,
  resumeExecutionApi,
  retryExecutionApi,
} from '@/services/automationApi'
import type {
  AutomationOverview,
  WorkflowApproval,
  WorkflowDefinition,
  WorkflowExecution,
  WorkflowSchedule,
  WorkflowStepExecution,
} from '@/types/automation'

const REGISTERED_HANDLERS = [
  'COMPANY_AUTHORIZATION_CHECK',
  'JOB_GENERATION',
  'JOB_VALIDATION',
  'JOB_MODIFICATION',
  'REMOTE_ELIGIBILITY',
  'JOB_APPROVAL_WAIT',
  'PUBLISHING_ELIGIBILITY',
  'JOB_PUBLISHING',
  'PUBLISHING_RECONCILIATION',
  'MAINTENANCE_CHECK',
]

export function AutomationPage() {
  const [tab, setTab] = useState<'workflows' | 'executions' | 'approvals' | 'schedules'>(
    'workflows',
  )
  const [overview, setOverview] = useState<AutomationOverview | null>(null)
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([])
  const [executions, setExecutions] = useState<WorkflowExecution[]>([])
  const [selectedSteps, setSelectedSteps] = useState<WorkflowStepExecution[]>([])
  const [approvals, setApprovals] = useState<WorkflowApproval[]>([])
  const [schedules, setSchedules] = useState<WorkflowSchedule[]>([])

  // Controlled workflow builder state
  const [wfName, setWfName] = useState('')
  const [wfSlug, setWfSlug] = useState('')
  const [wfType, setWfType] = useState('SCHEDULED_MAINTENANCE')
  const [stepHandler, setStepHandler] = useState('MAINTENANCE_CHECK')
  const [requiresApproval, setRequiresApproval] = useState(false)

  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function loadAll() {
    setError(null)
    try {
      const [ov, wfs, exs, apps, schs] = await Promise.all([
        fetchAutomationOverviewApi(),
        listWorkflowsApi(),
        listExecutionsApi(),
        listWorkflowApprovalsApi(),
        listSchedulesApi(),
      ])
      setOverview(ov)
      setWorkflows(wfs)
      setExecutions(exs)
      setApprovals(apps)
      setSchedules(schs)
    } catch {
      setError('Failed to load automation control center data.')
    }
  }

  useEffect(() => {
    void loadAll()
  }, [])

  async function handleCreateWorkflow(e: React.FormEvent) {
    e.preventDefault()
    if (!wfName.trim() || !wfSlug.trim()) return
    setError(null)
    setMessage(null)
    try {
      const created = await createWorkflowApi({
        name: wfName.trim(),
        slug: wfSlug.trim(),
        workflow_type: wfType,
        steps: [
          {
            step_key: 'step_1',
            name: `Run ${stepHandler}`,
            handler_type: stepHandler,
            execution_order: 1,
            requires_human_approval: requiresApproval,
          },
        ],
      })
      setMessage(`Created workflow "${created.name}" v${created.version} (DRAFT).`)
      setWfName('')
      setWfSlug('')
      await loadAll()
    } catch {
      setError('Failed to create workflow definition.')
    }
  }

  async function handleActivate(id: string) {
    setError(null)
    try {
      await activateWorkflowApi(id)
      setMessage('Workflow activated.')
      await loadAll()
    } catch {
      setError('Failed to activate workflow.')
    }
  }

  async function handleExecute(id: string) {
    setError(null)
    try {
      const res = await executeWorkflowApi(id, {})
      setMessage(`Execution ${res.execution.status} (${res.execution.id.slice(0, 8)}).`)
      await loadAll()
    } catch {
      setError('Failed to execute workflow.')
    }
  }

  async function handleInspectSteps(executionId: string) {
    try {
      const steps = await getExecutionStepsApi(executionId)
      setSelectedSteps(steps)
    } catch {
      setError('Failed to load step timeline.')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Automation Control Center
        </h1>
        <p className="text-sm text-slate-600">
          Coordinate reusable workflows, monitor executions, manage approval
          checkpoints, and inspect scheduled maintenance across Phases 3–9.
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

      {overview && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Active Workflows</div>
            <div className="text-xl font-semibold text-slate-900">
              {overview.active_workflows} / {overview.total_workflows}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Running</div>
            <div className="text-xl font-semibold text-indigo-700">
              {overview.running_executions}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Waiting Approval</div>
            <div className="text-xl font-semibold text-amber-700">
              {overview.waiting_for_approval}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Completed</div>
            <div className="text-xl font-semibold text-emerald-700">
              {overview.completed_executions}
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="text-xs text-slate-500">Failed / Reconcile</div>
            <div className="text-xl font-semibold text-red-700">
              {overview.failed_executions + overview.needs_reconciliation}
            </div>
          </div>
        </div>
      )}

      <div className="flex gap-2 border-b border-slate-200 pb-2">
        {(['workflows', 'executions', 'approvals', 'schedules'] as const).map((t) => (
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

      {tab === 'workflows' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <form
            onSubmit={handleCreateWorkflow}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-4"
          >
            <h2 className="text-base font-semibold text-slate-900">
              Workflow Builder
            </h2>
            <input
              aria-label="Workflow Name"
              type="text"
              required
              placeholder="Workflow Name"
              value={wfName}
              onChange={(e) => setWfName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              aria-label="Workflow Slug"
              type="text"
              required
              placeholder="workflow-slug"
              value={wfSlug}
              onChange={(e) => setWfSlug(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              aria-label="Workflow Type"
              value={wfType}
              onChange={(e) => setWfType(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="COMPANY_ONBOARDING">COMPANY_ONBOARDING</option>
              <option value="DOMAIN_PROVISIONING">DOMAIN_PROVISIONING</option>
              <option value="JOB_GENERATION">JOB_GENERATION</option>
              <option value="JOB_MODIFICATION">JOB_MODIFICATION</option>
              <option value="CONTROLLED_PUBLISHING">CONTROLLED_PUBLISHING</option>
              <option value="SCHEDULED_MAINTENANCE">SCHEDULED_MAINTENANCE</option>
            </select>
            <select
              aria-label="Step Handler"
              value={stepHandler}
              onChange={(e) => setStepHandler(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {REGISTERED_HANDLERS.map((h) => (
                <option key={h} value={h}>
                  {h}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={requiresApproval}
                onChange={(e) => setRequiresApproval(e.target.checked)}
              />
              Require Human Approval Checkpoint
            </label>
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700"
            >
              Create Workflow Definition
            </button>
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-8">
            <h2 className="text-base font-semibold text-slate-900 mb-3">
              Workflow Library ({workflows.length})
            </h2>
            <div className="divide-y divide-slate-100">
              {workflows.map((wf) => (
                <div
                  key={wf.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-900">
                      {wf.name} (v{wf.version})
                    </div>
                    <div className="text-slate-500">
                      {wf.workflow_type} · {wf.status} · {wf.steps.length} step(s)
                    </div>
                  </div>
                  <div className="flex gap-2">
                    {wf.status === 'DRAFT' && (
                      <button
                        type="button"
                        onClick={() => void handleActivate(wf.id)}
                        className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1 font-medium text-emerald-700"
                      >
                        Activate
                      </button>
                    )}
                    {wf.status === 'ACTIVE' && (
                      <button
                        type="button"
                        onClick={() => void handleExecute(wf.id)}
                        className="rounded-lg bg-indigo-600 px-3 py-1 font-medium text-white"
                      >
                        Execute
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'executions' && (
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="text-base font-semibold text-slate-900">
            Execution Monitor ({executions.length})
          </h2>
          <div className="divide-y divide-slate-100">
            {executions.map((ex) => (
              <div
                key={ex.id}
                className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs"
              >
                <div>
                  <div className="font-semibold text-slate-900">
                    Execution {ex.id.slice(0, 8)} · {ex.status}
                  </div>
                  <div className="text-slate-500">
                    Trigger: {ex.trigger_type} · Step: {ex.current_step_key || '—'}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void handleInspectSteps(ex.id)}
                    className="rounded border border-slate-300 px-2.5 py-1"
                  >
                    Steps
                  </button>
                  {ex.status === 'RUNNING' && (
                    <button
                      type="button"
                      onClick={() => void pauseExecutionApi(ex.id).then(loadAll)}
                      className="rounded border border-amber-300 px-2.5 py-1 text-amber-700"
                    >
                      Pause
                    </button>
                  )}
                  {ex.status === 'PAUSED' && (
                    <button
                      type="button"
                      onClick={() => void resumeExecutionApi(ex.id).then(loadAll)}
                      className="rounded border border-emerald-300 px-2.5 py-1 text-emerald-700"
                    >
                      Resume
                    </button>
                  )}
                  {ex.status === 'FAILED' && (
                    <button
                      type="button"
                      onClick={() => void retryExecutionApi(ex.id).then(loadAll)}
                      className="rounded border border-indigo-300 px-2.5 py-1 text-indigo-700"
                    >
                      Retry
                    </button>
                  )}
                  {!['COMPLETED', 'CANCELLED', 'FAILED'].includes(ex.status) && (
                    <button
                      type="button"
                      onClick={() => void cancelExecutionApi(ex.id).then(loadAll)}
                      className="rounded border border-red-300 px-2.5 py-1 text-red-700"
                    >
                      Cancel
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>

          {selectedSteps.length > 0 && (
            <div className="border-t border-slate-200 pt-4 space-y-2">
              <h3 className="text-xs font-semibold uppercase text-slate-500">
                Step Timeline
              </h3>
              {selectedSteps.map((s) => (
                <div
                  key={s.id}
                  className="flex justify-between rounded bg-slate-50 px-3 py-2 text-xs"
                >
                  <span>
                    {s.step_key} ({s.handler_type})
                  </span>
                  <span>
                    {s.status} · Attempts: {s.attempt_count}/{s.max_attempts}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'approvals' && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            Workflow Approval Checkpoints ({approvals.length})
          </h2>
          {approvals.map((a) => (
            <div
              key={a.id}
              className="flex items-center justify-between border-b border-slate-100 py-2 text-xs"
            >
              <span>
                {a.approval_type} · Status: {a.status}
              </span>
              {a.status === 'PENDING' && (
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      void approveWorkflowCheckpointApi(a.id, 'Approved').then(loadAll)
                    }
                    className="rounded bg-emerald-600 px-3 py-1 text-white"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      void rejectWorkflowCheckpointApi(a.id, 'Rejected').then(loadAll)
                    }
                    className="rounded bg-red-600 px-3 py-1 text-white"
                  >
                    Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'schedules' && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-base font-semibold text-slate-900">
            Schedule Manager ({schedules.length})
          </h2>
          {schedules.map((s) => (
            <div
              key={s.id}
              className="flex items-center justify-between border-b border-slate-100 py-2 text-xs"
            >
              <span>
                {s.name} ({s.schedule_type} · {s.timezone})
              </span>
              <span>{s.status}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
