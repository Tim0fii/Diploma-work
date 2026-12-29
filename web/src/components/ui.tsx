import { TriangleAlert } from 'lucide-react'
import { type ComponentProps, type ReactNode, useState } from 'react'

const control =
  'h-8 rounded-md border border-line bg-surface px-2 text-ink placeholder:text-muted disabled:opacity-50'

export function Input(props: ComponentProps<'input'>) {
  return <input {...props} className={`${control} ${props.className ?? ''}`} />
}

export function Select(props: ComponentProps<'select'>) {
  return <select {...props} className={`${control} ${props.className ?? ''}`} />
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-muted">{label}</span>
      {children}
    </label>
  )
}

export function Button({
  variant = 'secondary',
  ...props
}: ComponentProps<'button'> & { variant?: 'primary' | 'secondary' }) {
  const look =
    variant === 'primary'
      ? 'bg-accent text-page font-medium hover:brightness-110'
      : 'border border-line bg-surface hover:bg-raised'
  return (
    <button
      type="button"
      {...props}
      className={`inline-flex h-8 items-center justify-center gap-1.5 rounded-md px-3 whitespace-nowrap disabled:opacity-50 ${look} ${props.className ?? ''}`}
    />
  )
}

/** Asks for a second click instead of opening a dialog. */
export function ConfirmButton({
  children,
  confirmLabel,
  onConfirm,
  disabled = false,
}: {
  children: ReactNode
  confirmLabel: string
  onConfirm: () => void
  disabled?: boolean
}) {
  const [asking, setAsking] = useState(false)
  if (!asking) {
    return (
      <Button
        disabled={disabled}
        onClick={() => {
          setAsking(true)
        }}
      >
        {children}
      </Button>
    )
  }
  return (
    <Button
      autoFocus
      className="border-critical"
      onBlur={() => {
        setAsking(false)
      }}
      onClick={() => {
        setAsking(false)
        onConfirm()
      }}
    >
      {confirmLabel}
    </Button>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>{children}</section>
  )
}

export function PageHeader({
  title,
  subtitle,
  children,
}: {
  title: ReactNode
  subtitle?: ReactNode
  children?: ReactNode
}) {
  return (
    <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold break-words">{title}</h1>
        {subtitle && <div className="mt-1 text-muted">{subtitle}</div>}
      </div>
      {children && <div className="flex flex-wrap items-end gap-2">{children}</div>}
    </header>
  )
}

export function ErrorPanel({ error, stale = false }: { error: Error; stale?: boolean }) {
  return (
    <div
      role="alert"
      className="mb-4 flex items-start gap-2 rounded-lg border border-critical/60 bg-surface p-3"
    >
      <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-critical" />
      <div>
        <p>{error.message}</p>
        {stale && <p className="text-muted">Showing the last data that was received.</p>}
      </div>
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="p-8 text-center text-muted">{children}</p>
}

/** Loading, error and data states of a query. Data stays visible when a refresh fails. */
export function QueryView<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: Error | null; isPlaceholderData: boolean }
  children: (data: T) => ReactNode
}) {
  const { data, error, isPlaceholderData } = query
  return (
    <>
      {error && <ErrorPanel error={error} stale={data !== undefined} />}
      {data === undefined && !error && <Empty>Loading…</Empty>}
      {data !== undefined && (
        <div className={isPlaceholderData ? 'opacity-50 transition-opacity' : ''}>
          {children(data)}
        </div>
      )}
    </>
  )
}

export function Table({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        <thead className="border-b border-line text-xs text-muted">
          <tr>
            {head.map((cell, index) => (
              <th key={index} className="px-3 py-2 font-medium whitespace-nowrap">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  )
}

export function Cell({ children, className = '' }: { children?: ReactNode; className?: string }) {
  return <td className={`px-3 py-2 ${className}`}>{children}</td>
}
