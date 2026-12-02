import {
  Activity,
  BarChart3,
  Bot,
  Briefcase,
  Building2,
  CheckSquare,
  Globe,
  Layers,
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

interface NavGroup {
  title: string
  items: NavItem[]
}

const navGroups: NavGroup[] = [
  {
    title: 'Overview',
    items: [{ to: '/', label: 'Dashboard', icon: LayoutDashboard }],
  },
  {
    title: 'Company & Infra',
    items: [
      { to: '/companies', label: 'Companies', icon: Building2, requiredPermissions: ['companies.read'] },
      { to: '/domains', label: 'Domains', icon: Globe, requiredPermissions: ['domains.read'] },
      {
        to: '/integrations',
        label: 'Employer Integrations',
        icon: Link2,
        requiredPermissions: ['indeed.integration.read'],
      },
    ],
  },
  {
    title: 'Jobs & Publishing',
    items: [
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
    ],
  },
  {
    title: 'Operations & Admin',
    items: [
      {
        to: '/automation',
        label: 'Automation',
        icon: Activity,
        requiredRoles: ['OPERATIONS_MANAGER'],
      },
      { to: '/analytics', label: 'Analytics', icon: BarChart3, requiredPermissions: ['analytics.read'] },
      { to: '/settings', label: 'Settings', icon: Settings, requiredPermissions: ['settings.manage'] },
      { to: '/profile', label: 'Profile', icon: User },
    ],
  },
]

export function Sidebar() {
  const { sidebarOpen, setSidebarOpen } = useUIStore()
  const user = useAuthStore((s) => s.user)

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: group.items.filter(
        (item) =>
          hasRole(user, item.requiredRoles) && hasPermission(user, item.requiredPermissions),
      ),
    }))
    .filter((group) => group.items.length > 0)

  const initials = (user?.full_name || 'U')
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <>
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 backdrop-blur-xs lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-50 flex w-64 shrink-0 flex-col border-r bg-card transition-transform duration-200 lg:static lg:translate-x-0',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        <div className="flex h-16 items-center justify-between border-b px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
              <Layers className="h-4.5 w-4.5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-foreground">
                Job Posting Engine
              </div>
              <div className="text-[11px] font-medium text-muted-foreground">
                Indeed ATS &amp; Ops
              </div>
            </div>
          </div>
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4" aria-label="Main navigation">
          {visibleGroups.map((group) => (
            <div key={group.title} className="space-y-1">
              <div className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground/80">
                {group.title}
              </div>
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/'}
                    onClick={() => setSidebarOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        'group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                        isActive
                          ? 'bg-primary/10 font-semibold text-primary'
                          : 'font-medium text-muted-foreground hover:bg-muted/70 hover:text-foreground',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          className={cn(
                            'h-4 w-4 shrink-0 transition-colors',
                            isActive
                              ? 'text-primary'
                              : 'text-muted-foreground group-hover:text-foreground',
                          )}
                        />
                        <span>{item.label}</span>
                      </>
                    )}
                  </NavLink>
                )
              })}
            </div>
          ))}
        </nav>

        {user && (
          <div className="border-t p-3">
            <div className="flex items-center gap-2.5 rounded-xl bg-muted/50 p-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/15 text-xs font-bold text-primary">
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-foreground">{user.full_name}</p>
                <p className="truncate text-[11px] font-medium text-primary">
                  {user.roles[0] || 'VIEWER'}
                </p>
              </div>
            </div>
          </div>
        )}
      </aside>
    </>
  )
}
