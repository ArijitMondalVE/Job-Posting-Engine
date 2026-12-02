import { LogOut, Menu, ShieldCheck, User } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { useHealth } from '@/hooks/useHealth'
import { logoutApi } from '@/services/api'
import { useAuthStore } from '@/store/authStore'
import { useUIStore } from '@/store/uiStore'

export function Header() {
  const navigate = useNavigate()
  const toggleSidebar = useUIStore((state) => state.toggleSidebar)
  const { user, clearAuth } = useAuthStore()
  const { data: health } = useHealth()

  async function handleLogout() {
    try {
      await logoutApi()
    } finally {
      clearAuth()
      navigate('/login', { replace: true })
    }
  }

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b bg-card/90 px-4 backdrop-blur-md lg:px-8">
      <div className="flex items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          onClick={toggleSidebar}
          aria-label="Toggle navigation"
        >
          <Menu className="h-5 w-5" />
        </Button>
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-semibold tracking-tight text-foreground sm:text-base">
            Automated Company &amp; Indeed Job Posting Engine
          </h2>
          {health?.environment && (
            <span className="hidden rounded-full border bg-muted/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground md:inline-flex">
              {health.environment}
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-3">
        {user && (
          <div className="flex items-center gap-2">
            <Link
              to="/profile"
              className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs transition-colors hover:bg-muted"
            >
              <User className="h-4 w-4 text-primary" />
              <div className="text-left">
                <div className="font-semibold leading-none text-foreground">{user.full_name}</div>
                <div className="mt-0.5 flex items-center gap-1 text-[11px] text-muted-foreground">
                  <ShieldCheck className="h-3 w-3 text-emerald-600" />
                  <span>{user.roles[0] || 'USER'}</span>
                </div>
              </div>
            </Link>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleLogout}
              aria-label="Logout"
              className="text-muted-foreground hover:text-destructive"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        )}
      </div>
    </header>
  )
}
