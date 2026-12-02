import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { changePasswordApi, fetchSessionsApi } from '@/services/api'
import { useAuthStore } from '@/store/authStore'

export function ProfilePage() {
  const user = useAuthStore((s) => s.user)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const { data: sessions = [] } = useQuery({
    queryKey: ['auth-sessions'],
    queryFn: fetchSessionsApi,
    enabled: Boolean(user),
  })

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setSuccess(null)

    if (newPassword.length < 8 || !/[a-zA-Z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setError('New password must be at least 8 characters and include letters and numbers.')
      return
    }

    setIsSubmitting(true)
    try {
      const res = await changePasswordApi({
        current_password: currentPassword,
        new_password: newPassword,
      })
      setSuccess(res.message)
      setCurrentPassword('')
      setNewPassword('')
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Unable to update password.'
      setError(detail)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Account Profile</h1>
        <p className="text-sm text-muted-foreground">
          View your assigned roles, permissions, and active sessions.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>User Details</CardTitle>
            <CardDescription>{user?.email}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div>
              <span className="font-medium">Name:</span> {user?.full_name}
            </div>
            <div>
              <span className="font-medium">Roles:</span>{' '}
              {user?.roles.length ? user.roles.join(', ') : 'None'}
            </div>
            <div>
              <span className="font-medium">Permissions:</span>{' '}
              {user?.permissions.length ? user.permissions.join(', ') : 'None'}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Change Password</CardTitle>
            <CardDescription>Other active sessions will be revoked after update.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleChangePassword} className="space-y-3" noValidate>
              {error && (
                <div className="rounded-md border border-destructive/50 bg-destructive/10 p-2 text-sm text-destructive">
                  {error}
                </div>
              )}
              {success && (
                <div className="rounded-md border border-emerald-500/50 bg-emerald-500/10 p-2 text-sm text-emerald-700">
                  {success}
                </div>
              )}
              <input
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Current password"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                required
              />
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                required
              />
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting ? 'Updating...' : 'Update Password'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Active Sessions ({sessions.length})</CardTitle>
          <CardDescription>Current authenticated refresh sessions for your account.</CardDescription>
        </CardHeader>
        <CardContent>
          {sessions.length === 0 ? (
            <p className="text-sm text-muted-foreground">No active refresh sessions recorded.</p>
          ) : (
            <ul className="space-y-2 text-sm">
              {sessions.map((session) => (
                <li key={session.id} className="rounded-md border p-3">
                  <div className="font-medium">{session.user_agent || 'Unknown client'}</div>
                  <div className="text-xs text-muted-foreground">
                    IP: {session.ip_address || 'unknown'} · Expires:{' '}
                    {new Date(session.expires_at).toLocaleString()}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
