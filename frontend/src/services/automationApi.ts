import { apiClient } from '@/services/api'
import type {
  AutomationOverview,
  WorkflowApproval,
  WorkflowDefinition,
  WorkflowExecution,
  WorkflowSchedule,
  WorkflowStepExecution,
} from '@/types/automation'

export async function fetchAutomationOverviewApi(): Promise<AutomationOverview> {
  const { data } = await apiClient.get<AutomationOverview>(
    '/automation/monitoring/overview',
  )
  return data
}

export async function listWorkflowsApi(): Promise<WorkflowDefinition[]> {
  const { data } = await apiClient.get<WorkflowDefinition[]>('/automation/workflows')
  return data
}

export async function createWorkflowApi(payload: {
  name: string
  slug: string
  workflow_type: string
  trigger_type?: string
  steps: Array<{
    step_key: string
    name: string
    handler_type: string
    dependencies?: string[]
    execution_order?: number
    requires_human_approval?: boolean
  }>
}): Promise<WorkflowDefinition> {
  const { data } = await apiClient.post<WorkflowDefinition>(
    '/automation/workflows',
    payload,
  )
  return data
}

export async function activateWorkflowApi(
  workflowId: string,
): Promise<WorkflowDefinition> {
  const { data } = await apiClient.post<WorkflowDefinition>(
    `/automation/workflows/${workflowId}/activate`,
    {},
  )
  return data
}

export async function executeWorkflowApi(
  workflowId: string,
  payload?: { company_id?: string | null; input_data?: Record<string, unknown> },
): Promise<{ execution: WorkflowExecution; idempotent_replay: boolean }> {
  const { data } = await apiClient.post(
    `/automation/workflows/${workflowId}/execute`,
    payload ?? {},
  )
  return data
}

export async function listExecutionsApi(): Promise<WorkflowExecution[]> {
  const { data } = await apiClient.get<WorkflowExecution[]>('/automation/executions')
  return data
}

export async function getExecutionStepsApi(
  executionId: string,
): Promise<WorkflowStepExecution[]> {
  const { data } = await apiClient.get<WorkflowStepExecution[]>(
    `/automation/executions/${executionId}/steps`,
  )
  return data
}

export async function pauseExecutionApi(
  executionId: string,
): Promise<WorkflowExecution> {
  const { data } = await apiClient.post<WorkflowExecution>(
    `/automation/executions/${executionId}/pause`,
    {},
  )
  return data
}

export async function resumeExecutionApi(
  executionId: string,
): Promise<WorkflowExecution> {
  const { data } = await apiClient.post<WorkflowExecution>(
    `/automation/executions/${executionId}/resume`,
    {},
  )
  return data
}

export async function cancelExecutionApi(
  executionId: string,
): Promise<WorkflowExecution> {
  const { data } = await apiClient.post<WorkflowExecution>(
    `/automation/executions/${executionId}/cancel`,
    {},
  )
  return data
}

export async function retryExecutionApi(
  executionId: string,
): Promise<WorkflowExecution> {
  const { data } = await apiClient.post<WorkflowExecution>(
    `/automation/executions/${executionId}/retry`,
    {},
  )
  return data
}

export async function listWorkflowApprovalsApi(): Promise<WorkflowApproval[]> {
  const { data } = await apiClient.get<WorkflowApproval[]>('/automation/approvals')
  return data
}

export async function approveWorkflowCheckpointApi(
  approvalId: string,
  comment?: string,
): Promise<WorkflowApproval> {
  const { data } = await apiClient.post<WorkflowApproval>(
    `/automation/approvals/${approvalId}/approve`,
    { comment },
  )
  return data
}

export async function rejectWorkflowCheckpointApi(
  approvalId: string,
  comment?: string,
): Promise<WorkflowApproval> {
  const { data } = await apiClient.post<WorkflowApproval>(
    `/automation/approvals/${approvalId}/reject`,
    { comment },
  )
  return data
}

export async function listSchedulesApi(): Promise<WorkflowSchedule[]> {
  const { data } = await apiClient.get<WorkflowSchedule[]>('/automation/schedules')
  return data
}
