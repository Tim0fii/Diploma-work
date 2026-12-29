import { Activity, KeyRound, LogOut, Network, ScrollText, Users, Waypoints } from 'lucide-react'
import { NavLink, Navigate, Outlet, useLocation } from 'react-router'

import { logout } from '../api/client'
import { useSession } from '../api/session'
import { TIME_ZONE } from '../lib/format'
import { Button, Empty } from './ui'

const PAGES = [
  { to: '/', label: 'Services', icon: Activity },
  { to: '/graph', label: 'Dependencies', icon: Network },
  { to: '/logs', label: 'Logs', icon: ScrollText },
  { to: '/traces', label: 'Traces', icon: Waypoints },
]
const ADMIN_PAGES = [
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/api-keys', label: 'API keys', icon: KeyRound },
]

export function Layout() {
  const { status, user } = useSession()
  const location = useLocation()
  if (status === 'loading') return <Empty>Loading…</Empty>
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  }
  const pages = user.role === 'admin' ? [...PAGES, ...ADMIN_PAGES] : PAGES
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col border-line bg-surface p-3 max-md:border-b md:sticky md:top-0 md:h-screen md:w-52 md:border-r">
        <p className="px-2 pb-3 text-lg font-semibold">Sentinel</p>
        <nav className="flex flex-wrap gap-1 md:flex-col">
          {pages.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-raised ${isActive ? 'bg-raised font-medium' : 'text-muted'}`
              }
            >
              <Icon aria-hidden className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto flex flex-wrap items-center justify-between gap-2 px-2 pt-3 text-xs text-muted">
          <div className="min-w-0">
            <p className="truncate text-ink" title={user.email}>
              {user.email}
            </p>
            <p>{user.role}</p>
            <p>Times in {TIME_ZONE}</p>
          </div>
          <Button onClick={() => void logout()}>
            <LogOut aria-hidden className="size-4" />
            Log out
          </Button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-6">
        <Outlet />
      </main>
    </div>
  )
}
