import {
  Activity,
  BarChart3,
  Bot,
  Briefcase,
  Building2,
  CheckSquare,
  Globe,
  LayoutDashboard,
  Link2,
  Send,
  Settings,
  Sparkles,
  User,
  X,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { hasPermission, hasRole, useAuthStore } from '@/store/authStore'
import { useUIStore } from '@/store/uiStore'
import { cn } from '@/utils/cn'

interface NavItem {
  to: string
  label: string
  icon: typeof LayoutDashboard
  requiredRoles?: string[]
  requiredPermissions?: string[]
}

const navItems: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/companies', label: 'Companies', icon: Building2, requiredPermissions: ['companies.read'] },
  { to: '/domains', label: 'Domains', icon: Globe, requiredPermissions: ['domains.read'] },
  {
    to: '/integrations',
    label: 'Employer Integrations',
    icon: Link2,
    requiredPermissions: ['indeed.integration.read'],
  },
  { to: '/jobs', label: 'Job Management', icon: Briefcase, requiredPermissions: ['jobs.read'] },
  { to: '/ai-editor', label: 'AI Job Editor', icon: Bot, requiredPermissions: ['jobs.create'] },
  {
    to: '/modifications',
    label: 'Job Modifications',
    icon: Sparkles,
    requiredPermissions: ['jobs.modifications.read'],
  },
  { to: '/approvals', label: 'Approvals', icon: CheckSquare, requiredPermissions: ['jobs.approvals.read'] },
  { to: '/publishing', label: 'Publishing', icon: Send, requiredPermissions: ['jobs.publishing.read'] },
  {
    to: '/automation',
    label: 'Automation',
    icon: Activity,
    requiredRoles: ['OPERATIONS_MANAGER'],
  },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, requiredPermissions: ['analytics.read'] },
  { to: '/settings', label: 'Settings', icon: Settings, requiredPermissions: ['settings.manage'] },
  { to: '/profile', label: 'Profile', icon: User },
]

export function Sidebar() {
  const { sidebarOpen, setSidebarOpen } = useUIStore()
  const user = useAuthStore((s) => s.user)

  const visibleItems = navItems.filter(
    (item) =>
      hasRole(user, item.requiredRoles) && hasPermission(user, item.requiredPermissions),
  )

  return (
    <>
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r bg-card transition-transform duration-200 lg:static lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 items-center justify-between border-b px-4">
          <span className="text-sm font-semibold tracking-tight">Job Posting Engine</span>
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </Button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Main Navigation">
          {visibleItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t p-4 text-xs text-muted-foreground">Phase 2 · Auth &amp; RBAC</div>
      </aside>
    </>
  )
}
