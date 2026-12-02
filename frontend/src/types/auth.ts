export interface AuthUser {
  id: string
  email: string
  full_name: string
  is_active: boolean
  is_verified: boolean
  is_superuser: boolean
  roles: string[]
  permissions: string[]
  company_ids: string[]
  created_at: string
  last_login_at: string | null
}

export interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}

export interface SessionInfo {
  id: string
  created_at: string
  expires_at: string
  user_agent: string | null
  ip_address: string | null
}

export interface LoginPayload {
  email: string
  password: string
  captcha_token?: string
}

export interface RegisterPayload {
  full_name: string
  email: string
  password: string
  captcha_token?: string
}

export interface ChangePasswordPayload {
  current_password: string
  new_password: string
}

export interface ResetPasswordPayload {
  token: string
  new_password: string
}
