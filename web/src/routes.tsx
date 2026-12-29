import type { RouteObject } from 'react-router'

import { Layout } from './components/Layout'
import { AdminOnly, NotFound, Providers } from './components/routing'
import { ApiKeysPage } from './pages/ApiKeysPage'
import { GraphPage } from './pages/GraphPage'
import { LoginPage } from './pages/LoginPage'
import { LogsPage } from './pages/LogsPage'
import { ServicePage } from './pages/ServicePage'
import { ServicesPage } from './pages/ServicesPage'
import { TracePage } from './pages/TracePage'
import { TracesPage } from './pages/TracesPage'
import { UsersPage } from './pages/UsersPage'

export const routes: RouteObject[] = [
  {
    element: <Providers />,
    children: [
      { path: '/login', element: <LoginPage /> },
      {
        element: <Layout />,
        children: [
          { path: '/', element: <ServicesPage /> },
          { path: '/services/:name', element: <ServicePage /> },
          { path: '/graph', element: <GraphPage /> },
          { path: '/logs', element: <LogsPage /> },
          { path: '/traces', element: <TracesPage /> },
          { path: '/traces/:traceId', element: <TracePage /> },
          {
            path: '/admin',
            element: <AdminOnly />,
            children: [
              { path: 'users', element: <UsersPage /> },
              { path: 'api-keys', element: <ApiKeysPage /> },
            ],
          },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
]
