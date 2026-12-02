import { apiClient } from '@/services/api'
import type {
  AIAnalytics,
  ModificationAnalytics,
  PlatformOverviewMetrics,
  PublishingAnalytics,
  ReportExecution,
  SystemAlert,
  SystemHealthStatus,
} from '@/types/analytics'

export async function fetchPlatformOverviewApi(params?: {
  company_id?: string
  date_from?: string
  date_to?: string
}): Promise<PlatformOverviewMetrics> {
  const { data } = await apiClient.get<PlatformOverviewMetrics>(
    '/analytics/overview',
    { params },
  )
  return data
}

export async function fetchPublishingAnalyticsApi(): Promise<PublishingAnalytics> {
  const { data } = await apiClient.get<PublishingAnalytics>(
    '/analytics/publishing',
  )
  return data
}

export async function fetchAIAnalyticsApi(): Promise<AIAnalytics> {
  const { data } = await apiClient.get<AIAnalytics>('/analytics/ai')
  return data
}

export async function fetchModificationAnalyticsApi(): Promise<ModificationAnalytics> {
  const { data } = await apiClient.get<ModificationAnalytics>(
    '/analytics/modifications',
  )
  return data
}

export async function fetchSystemHealthApi(): Promise<SystemHealthStatus> {
  const { data } = await apiClient.get<SystemHealthStatus>('/monitoring/health')
  return data
}

export async function listAlertsApi(): Promise<SystemAlert[]> {
  const { data } = await apiClient.get<SystemAlert[]>('/monitoring/alerts')
  return data
}

export async function acknowledgeAlertApi(alertId: string): Promise<SystemAlert> {
  const { data } = await apiClient.post<SystemAlert>(
    `/monitoring/alerts/${alertId}/acknowledge`,
    {},
  )
  return data
}

export async function resolveAlertApi(alertId: string): Promise<SystemAlert> {
  const { data } = await apiClient.post<SystemAlert>(
    `/monitoring/alerts/${alertId}/resolve`,
    {},
  )
  return data
}

export async function listReportsApi(): Promise<ReportExecution[]> {
  const { data } = await apiClient.get<ReportExecution[]>('/reports')
  return data
}

export async function generateReportApi(payload: {
  report_type: string
  company_id?: string | null
}): Promise<ReportExecution> {
  const { data } = await apiClient.post<ReportExecution>(
    '/reports/generate',
    payload,
  )
  return data
}
