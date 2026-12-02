import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  Building2,
  CheckCircle2,
  CheckSquare,
  Globe,
  Send,
  ShieldCheck,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { SkeletonCard } from '@/components/common/Loaders'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { useHealth } from '@/hooks/useHealth'
import { hasPermission, hasRole, useAuthStore } from '@/store/authStore'

const quickActions = [
  {
    to: '/companies',
    title: 'Companies & Onboarding',
    desc: 'Discover commercial registers, verify entities, and record consent.',
    icon: Building2,
    requiredPermissions: ['companies.read'],
    accent: 'text-blue-600 bg-blue-50',
  },
  {
    to: '/domains',
    title: 'Domains & DNS',
    desc: 'Verify domain ownership and manage SPF/DKIM/DMARC plans.',
    icon: Globe,
    requiredPermissions: ['domains.read'],
    accent: 'text-emerald-600 bg-emerald-50',
  },
  {
    to: '/ai-editor',
    title: 'AI Job Editor',
    desc: 'Generate governed job drafts with provenance and quality checks.',
    icon: Bot,
    requiredPermissions: ['jobs.create'],
    accent: 'text-indigo-600 bg-indigo-50',
  },
  {
    to: '/approvals',
    title: 'Human Approvals',
    desc: 'Review immutable job versions with separation of duties.',
    icon: CheckSquare,
    requiredPermissions: ['jobs.approvals.read'],
    accent: 'text-purple-600 bg-purple-50',
  },
  {
    to: '/publishing',
    title: 'Controlled Publishing',
    desc: 'Dispatch approved jobs to Indeed ATS and reconcile sync status.',
    icon: Send,
    requiredPermissions: ['jobs.publishing.read'],
    accent: 'text-amber-600 bg-amber-50',
  },
  {
    to: '/analytics',
    title: 'Analytics & Monitoring',
    desc: 'Inspect KPIs, subsystem health, operational alerts, and CSVs.',
    icon: BarChart3,
    requiredPermissions: ['analytics.read'],
    accent: 'text-rose-600 bg-rose-50',
  },
]

const pipelineStages = [
  '1. Discover & Verify',
  '2. Provision DNS',
  '3. AI Draft & QA',
  '4. Human Approval',
  '5. Indeed Sync',
  '6. Orchestrate & Monitor',
]

export function DashboardPage() {
  const user = useAuthStore((s) => s.user)
  const { data: health, isLoading: healthLoading, isError: healthError } = useHealth()

  const visibleActions = quickActions.filter(
    (item) => hasRole(user, undefined) && hasPermission(user, item.requiredPermissions),
  )

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border bg-gradient-to-r from-slate-900 via-slate-800 to-indigo-950 p-6 text-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-0.5 text-xs font-medium text-indigo-200">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span>Role: {user?.roles[0] || 'VIEWER'}</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
            <p className="max-w-2xl text-sm text-slate-300">
              Welcome back{user?.full_name ? `, ${user.full_name}` : ''}. Centralized operations
              console for verified company onboarding, domain provisioning, governed AI job
              drafting, human approvals, and controlled Indeed ATS publishing.
            </p>
          </div>
          <Link
            to="/analytics"
            className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-slate-900 shadow-sm transition hover:bg-slate-100"
          >
            <Activity className="h-4 w-4 text-primary" />
            <span>View Live Monitoring</span>
          </Link>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
          {pipelineStages.map((stage) => (
            <div
              key={stage}
              className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2.5 py-2 text-[11px] font-medium text-slate-200"
            >
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              <span className="truncate">{stage}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {healthLoading ? (
          <>
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </>
        ) : (
          <>
            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription>API Gateway Status</CardDescription>
                <CardTitle className="flex items-center gap-2 text-xl">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      healthError || !health ? 'bg-destructive' : 'bg-emerald-500'
                    }`}
                  />
                  <span>{healthError || !health ? 'Unavailable' : 'Healthy'}</span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                Version {health?.version || '0.2.0'} · Environment{' '}
                <span className="font-mono uppercase">{health?.environment || 'unknown'}</span>
              </CardContent>
            </Card>

            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription>Active RBAC Scope</CardDescription>
                <CardTitle className="text-xl">{user?.roles.join(', ') || 'VIEWER'}</CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground tabular-nums">
                {user?.permissions.length || 0} granted permissions ·{' '}
                {user?.is_superuser ? 'Global Superuser' : `${user?.company_ids.length || 0} scoped companies`}
              </CardContent>
            </Card>

            <Card className="shadow-sm">
              <CardHeader className="pb-2">
                <CardDescription>Safety &amp; Publishing Gates</CardDescription>
                <CardTitle className="text-xl">Human-in-the-Loop</CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                Separation of duties, consent verification, and idempotent reconciliation active.
              </CardContent>
            </Card>
          </>
        )}
      </div>

      <div>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
          Authorized Workspaces
        </h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {visibleActions.map((item) => {
            const Icon = item.icon
            return (
              <Link key={item.to} to={item.to} className="group block">
                <Card className="h-full shadow-sm transition-all duration-150 group-hover:-translate-y-0.5 group-hover:border-primary/40 group-hover:shadow-md">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                      <div className={`rounded-xl p-2.5 ${item.accent}`}>
                        <Icon className="h-5 w-5" />
                      </div>
                      <ArrowRight className="h-4 w-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
                    </div>
                    <CardTitle className="pt-2 text-base">{item.title}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-xs leading-relaxed text-muted-foreground">{item.desc}</p>
                  </CardContent>
                </Card>
              </Link>
            )
          })}
        </div>
      </div>
    </div>
  )
}
