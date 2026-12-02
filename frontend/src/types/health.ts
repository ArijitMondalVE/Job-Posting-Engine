export interface HealthResponse {
  status: string
  service: string
  version: string
  environment: string
}

export interface DependencyHealthResponse {
  status: string
  dependency: string
  detail?: string
}
