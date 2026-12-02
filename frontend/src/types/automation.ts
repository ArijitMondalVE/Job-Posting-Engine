export interface WorkflowStepDefinition {
  id: string
  step_key: string
  name: string
  description: string | null
  handler_type: string
  configuration: Record<string, unknown>
  dependencies: string[]
  execution_order: number
  timeout_seconds: number
  retry_policy: Record<string, unknown>
  is_required: boolean
  requires_human_approval: boolean
}

export interface WorkflowDefinition {
  id: string
  name: string
  slug: string
  description: string | null
  workflow_type: string
  version: number
  status: string
  configuration: Record<string, unknown>
  trigger_type: string
  created_by: string | null
  created_at: string
  updated_at: string
  steps: WorkflowStepDefinition[]
}

export interface WorkflowExecution {
  id: string
  workflow_definition_id: string
  workflow_definition_version: number
  company_id: string | null
  triggered_by: string | null
  trigger_type: string
  trigger_reference: string | null
  status: string
  input_data: Record<string, unknown>
  result_data: Record<string, unknown>
  current_step_key: string | null
  correlation_id: string
  idempotency_key: string
  started_at: string | null
  completed_at: string | null
  paused_at: string | null
  created_at: string
  updated_at: string
}

export interface WorkflowStepExecution {
  id: string
  workflow_execution_id: string
  step_definition_id: string
  step_key: string
  handler_type: string
  status: string
  input_data: Record<string, unknown>
  output_data: Record<string, unknown>
  error_code: string | null
  error_message: string | null
  attempt_count: number
  max_attempts: number
  started_at: string | null
  completed_at: string | null
  next_retry_at: string | null
}

export interface WorkflowApproval {
  id: string
  workflow_execution_id: string
  workflow_step_execution_id: string
  company_id: string | null
  approval_type: string
  requested_by: string | null
  assigned_to: string | null
  status: string
  approval_context: Record<string, unknown>
  comment: string | null
  decided_by: string | null
  decided_at: string | null
  expires_at: string | null
  created_at: string
}

export interface WorkflowSchedule {
  id: string
  workflow_definition_id: string
  company_id: string | null
  name: string
  schedule_type: string
  cron_expression: string | null
  interval_seconds: number | null
  timezone: string
  status: string
  next_run_at: string | null
  last_run_at: string | null
  created_at: string
}

export interface AutomationOverview {
  total_workflows: number
  active_workflows: number
  running_executions: number
  waiting_for_approval: number
  completed_executions: number
  failed_executions: number
  needs_reconciliation: number
  pending_approvals: number
  active_schedules: number
  pending_outbox_events: number
}
