import { QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Navigate, Outlet } from 'react-router'

import { createQueryClient } from '../api/queries'
import { useSession } from '../api/session'
import { Empty } from './ui'

export function Providers() {
  const [client] = useState(createQueryClient)
  return (
    <QueryClientProvider client={client}>
      <Outlet />
    </QueryClientProvider>
  )
}

/** Only hides the pages; the API enforces the role on every request. */
export function AdminOnly() {
  const isAdmin = useSession((session) => session.user?.role === 'admin')
  return isAdmin ? <Outlet /> : <Navigate to="/" replace />
}

export function NotFound() {
  return (
    <Empty>
      This page does not exist.{' '}
      <Link to="/" className="text-accent hover:underline">
        Go to services
      </Link>
    </Empty>
  )
}
