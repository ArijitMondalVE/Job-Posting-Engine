import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AutomationPage } from '@/pages/AutomationPage'
import * as automationApi from '@/services/automationApi'

vi.mock('@/services/automationApi', () => ({
  fetchAutomationOverviewApi: vi.fn().mockResolvedValue({
    total_workflows: 1,
    active_workflows: 1,
    running_executions: 0,
    waiting_for_approval: 1,
    completed_executions: 2,
    failed_executions: 0,
    needs_reconciliation: 0,
    pending_approvals: 1,
    active_schedules: 1,
    pending_outbox_events: 0,
  }),
  listWorkflowsApi: vi.fn().mockResolvedValue([
    {
      id: 'wf-1',
      name: 'Maintenance Pipeline',
      slug: 'maintenance-pipeline',
      description: null,
      workflow_type: 'SCHEDULED_MAINTENANCE',
      version: 1,
      status: 'ACTIVE',
      configuration: {},
      trigger_type: 'MANUAL',
      created_by: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      steps: [
        {
          id: 'st-1',
          step_key: 'step_1',
          name: 'Check',
          description: null,
          handler_type: 'MAINTENANCE_CHECK',
          configuration: {},
          dependencies: [],
          execution_order: 1,
          timeout_seconds: 120,
          retry_policy: {},
          is_required: true,
          requires_human_approval: false,
        },
      ],
    },
  ]),
  listExecutionsApi: vi.fn().mockResolvedValue([]),
  listWorkflowApprovalsApi: vi.fn().mockResolvedValue([]),
  listSchedulesApi: vi.fn().mockResolvedValue([]),
  createWorkflowApi: vi.fn(),
  activateWorkflowApi: vi.fn(),
  executeWorkflowApi: vi.fn().mockResolvedValue({
    execution: {
      id: 'ex-1',
      workflow_definition_id: 'wf-1',
      workflow_definition_version: 1,
      company_id: null,
      triggered_by: 'u-1',
      trigger_type: 'MANUAL',
      trigger_reference: null,
      status: 'COMPLETED',
      input_data: {},
      result_data: {},
      current_step_key: null,
      correlation_id: 'corr-1',
      idempotency_key: 'k-1',
      started_at: null,
      completed_at: null,
      paused_at: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    },
    idempotent_replay: false,
  }),
  getExecutionStepsApi: vi.fn(),
  pauseExecutionApi: vi.fn(),
  resumeExecutionApi: vi.fn(),
  cancelExecutionApi: vi.fn(),
  retryExecutionApi: vi.fn(),
  approveWorkflowCheckpointApi: vi.fn(),
  rejectWorkflowCheckpointApi: vi.fn(),
}))

describe('AutomationPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders Automation Control Center and executes an active workflow', async () => {
    render(<AutomationPage />)

    await waitFor(() => {
      expect(screen.getByText(/Maintenance Pipeline/i)).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Execute' }))

    await waitFor(() => {
      expect(automationApi.executeWorkflowApi).toHaveBeenCalledWith('wf-1', {})
    })
  })
})
