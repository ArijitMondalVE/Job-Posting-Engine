import { LogOut, Menu, User } from 'lucide-react'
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
  const { data: health, isError, isLoading } = useHealth()

  async function handleLogout() {
    try {
      await logoutApi()
    } finally {
      clearAuth()
      navigate('/login', { replace: true })
    }
  }

  return (
    <header className="flex h-16 items-center justify-between border-b bg-card px-4 lg:px-6">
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
        <h2 className="text-sm font-medium text-muted-foreground sm:text-base">
          Automated Company &amp; Indeed Job Posting Engine
        </h2>
      </div>

      <div className="flex items-center gap-4">
        <div className="hidden items-center gap-2 text-xs sm:flex">
          <span
            className={`inline-block h-2.5 w-2.5 rounded-full ${
              isLoading
                ? 'bg-amber-400'
                : isError || !health
                  ? 'bg-destructive'
                  : 'bg-emerald-500'
            }`}
          />
          <span className="text-muted-foreground">
            {isLoading
              ? 'Checking API...'
              : isError || !health
                ? 'API Offline'
                : `API ${health.status}`}
          </span>
        </div>

        {user && (
          <div className="flex items-center gap-2 border-l pl-4">
            <Link
              to="/profile"
              className="flex items-center gap-2 rounded-md px-2 py-1 text-xs hover:bg-accent"
            >
              <User className="h-4 w-4 text-muted-foreground" />
              <div className="text-left">
                <div className="font-medium leading-none">{user.full_name}</div>
                <div className="text-[11px] text-muted-foreground">
                  {user.roles[0] || 'USER'}
                </div>
              </div>
            </Link>
            <Button
              variant="ghost"
              size="sm"
              onClick={handleLogout}
              aria-label="Logout"
              className="gap-1.5"
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Logout</span>
            </Button>
          </div>
        )}
      </div>
    </header>
  )
}
