import { CircleCheck, CircleQuestionMark, CircleX, TriangleAlert } from 'lucide-react'

import type { Health } from '../api/schemas'

const LOOK = {
  healthy: { icon: CircleCheck, color: 'text-good', label: 'Healthy' },
  degraded: { icon: TriangleAlert, color: 'text-warning', label: 'Degraded' },
  down: { icon: CircleX, color: 'text-critical', label: 'Down' },
  unknown: { icon: CircleQuestionMark, color: 'text-muted', label: 'Unknown' },
}

export function HealthBadge({ status }: { status: Health['status'] }) {
  const { icon: Icon, color, label } = LOOK[status]
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Icon aria-hidden className={`size-4 ${color}`} />
      {label}
    </span>
  )
}
