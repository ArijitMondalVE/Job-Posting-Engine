import { Shield, UserPlus, X } from 'lucide-react'
import { useEffect, useState } from 'react'

import { SkeletonTable, Spinner } from '@/components/common/Loaders'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  assignUserRoleApi,
  fetchRbacRolesApi,
  fetchRbacUsersApi,
  removeUserRoleApi,
  type RbacRole,
} from '@/services/api'
import { hasPermission, useAuthStore } from '@/store/authStore'
import type { AuthUser } from '@/types/auth'

export function SettingsPage() {
  const currentUser = useAuthStore((s) => s.user)
  const canAssignRoles = hasPermission(currentUser, ['roles.assign'])

  const [users, setUsers] = useState<AuthUser[]>([])
  const [roles, setRoles] = useState<RbacRole[]>([])
  const [selectedRoleByUser, setSelectedRoleByUser] = useState<Record<string, string>>({})
  const [isLoading, setIsLoading] = useState(true)
  const [busyUserId, setBusyUserId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  async function loadRbacData() {
    setIsLoading(true)
    setError(null)
    try {
      const [fetchedRoles, fetchedUsers] = await Promise.all([
        fetchRbacRolesApi(),
        fetchRbacUsersApi(),
      ])
      setRoles(fetchedRoles)
      setUsers(fetchedUsers)
      const defaults: Record<string, string> = {}
      const fallbackRole = fetchedRoles.find((r) => r.name === 'JOB_MANAGER')?.name || fetchedRoles[0]?.name || ''
      for (const u of fetchedUsers) {
        defaults[u.id] = fallbackRole
      }
      setSelectedRoleByUser(defaults)
    } catch {
      setError('Unable to load users and roles. Ensure you have users.read and roles.read permissions.')
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void loadRbacData()
  }, [])

  async function handleAssignRole(userId: string) {
    const roleName = selectedRoleByUser[userId]
    if (!roleName) return
    setBusyUserId(userId)
    setError(null)
    setMessage(null)
    try {
      const updated = await assignUserRoleApi(userId, roleName)
      setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)))
      setMessage(`Assigned ${roleName} to ${updated.email}.`)
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to assign role.'
      setError(typeof detail === 'string' ? detail : 'Failed to assign role.')
    } finally {
      setBusyUserId(null)
    }
  }

  async function handleRemoveRole(userId: string, roleName: string) {
    setBusyUserId(userId)
    setError(null)
    setMessage(null)
    try {
      const updated = await removeUserRoleApi(userId, roleName)
      setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)))
      setMessage(`Removed ${roleName} from ${updated.email}.`)
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to remove role.'
      setError(typeof detail === 'string' ? detail : 'Failed to remove role.')
    } finally {
      setBusyUserId(null)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Settings</h1>
          <p className="text-sm text-muted-foreground">
            Manage RBAC role assignments and system access controls.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void loadRbacData()} disabled={isLoading}>
          Refresh Users
        </Button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-700">
          {message}
        </div>
      )}

      <Card className="shadow-sm">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Shield className="h-5 w-5 text-primary" />
            <span>User &amp; Role Management</span>
          </CardTitle>
          <CardDescription>
            Assign or remove roles for registered accounts. Role changes take effect on the user&apos;s next sign-in or token refresh.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <SkeletonTable rows={4} />
          ) : users.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">No user accounts found.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <th className="pb-3 pr-4">User</th>
                    <th className="pb-3 pr-4">Assigned Roles</th>
                    {canAssignRoles && <th className="pb-3 text-right">Assign Role</th>}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {users.map((u) => {
                    const isBusy = busyUserId === u.id
                    return (
                      <tr key={u.id} className="align-middle">
                        <td className="py-3.5 pr-4">
                          <div className="font-medium text-foreground">{u.full_name}</div>
                          <div className="text-xs text-muted-foreground">{u.email}</div>
                        </td>
                        <td className="py-3.5 pr-4">
                          <div className="flex flex-wrap gap-1.5">
                            {u.roles.length === 0 ? (
                              <span className="text-xs text-muted-foreground">No roles</span>
                            ) : (
                              u.roles.map((roleName) => (
                                <span
                                  key={roleName}
                                  className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary"
                                >
                                  <span>{roleName}</span>
                                  {canAssignRoles && (
                                    <button
                                      type="button"
                                      disabled={isBusy}
                                      onClick={() => void handleRemoveRole(u.id, roleName)}
                                      aria-label={`Remove ${roleName} from ${u.email}`}
                                      className="rounded-full p-0.5 hover:bg-primary/20 disabled:opacity-50"
                                    >
                                      <X className="h-3 w-3" />
                                    </button>
                                  )}
                                </span>
                              ))
                            )}
                          </div>
                        </td>
                        {canAssignRoles && (
                          <td className="py-3.5 text-right">
                            <div className="inline-flex items-center gap-2">
                              <select
                                aria-label={`Select role for ${u.email}`}
                                value={selectedRoleByUser[u.id] || ''}
                                onChange={(e) =>
                                  setSelectedRoleByUser((prev) => ({
                                    ...prev,
                                    [u.id]: e.target.value,
                                  }))
                                }
                                className="h-9 rounded-lg border border-input bg-background px-2.5 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              >
                                {roles.map((r) => (
                                  <option key={r.id} value={r.name}>
                                    {r.name}
                                  </option>
                                ))}
                              </select>
                              <Button
                                size="sm"
                                disabled={isBusy || !selectedRoleByUser[u.id]}
                                onClick={() => void handleAssignRole(u.id)}
                              >
                                {isBusy ? (
                                  <Spinner size="sm" className="border-white/30 border-t-white" />
                                ) : (
                                  <>
                                    <UserPlus className="mr-1.5 h-3.5 w-3.5" />
                                    <span>Assign</span>
                                  </>
                                )}
                              </Button>
                            </div>
                          </td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
