import { Link } from 'react-router'

import { useServices } from '../api/queries'
import type { Service } from '../api/schemas'
import { HealthBadge } from '../components/HealthBadge'
import { Card, Empty, PageHeader, QueryView } from '../components/ui'
import { formatMs, formatPercent, formatRps, orDash } from '../lib/format'

const SEVERITY = { down: 0, degraded: 1, unknown: 2, healthy: 3 }

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="text-base font-medium whitespace-nowrap">{value}</dd>
    </div>
  )
}

function ServiceCard({ service }: { service: Service }) {
  const { name, health } = service
  return (
    <Link to={`/services/${encodeURIComponent(name)}`} className="rounded-lg">
      <Card className="flex h-full flex-col gap-3 p-4 hover:bg-raised">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="truncate text-base font-medium">{name}</h2>
            <p className="text-xs text-muted">
              {[service.language, service.source].filter(Boolean).join(' · ')}
            </p>
          </div>
          <HealthBadge status={health.status} />
        </div>
        <dl className="grid grid-cols-3 gap-2">
          <Figure label="Requests" value={orDash(service.rps, formatRps)} />
          <Figure label="Errors" value={orDash(service.error_ratio, formatPercent)} />
          <Figure label="p95 latency" value={orDash(service.p95_ms, formatMs)} />
        </dl>
        <p className="mt-auto text-xs text-muted">{health.reason}</p>
      </Card>
    </Link>
  )
}

export function ServicesPage() {
  const services = useServices()
  return (
    <>
      <PageHeader title="Services" subtitle="Health over the last 2 minutes" />
      <QueryView query={services}>
        {(data) =>
          data.length ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {[...data]
                .sort((a, b) => SEVERITY[a.health.status] - SEVERITY[b.health.status])
                .map((service) => (
                  <ServiceCard key={service.name} service={service} />
                ))}
            </div>
          ) : (
            <Empty>
              No service has sent telemetry yet. Start the lab, or connect an application with an API
              key.
            </Empty>
          )
        }
      </QueryView>
    </>
  )
}
