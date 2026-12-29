import { Copy } from 'lucide-react'
import { useRef, useState } from 'react'

import { useApiKeys, useCreateApiKey, useRevokeApiKey } from '../api/queries'
import {
  Button,
  Card,
  Cell,
  ConfirmButton,
  Empty,
  ErrorPanel,
  Field,
  Input,
  PageHeader,
  QueryView,
  Table,
} from '../components/ui'
import { formatDateTime } from '../lib/format'

function NewKey({ value }: { value: string }) {
  const [copied, setCopied] = useState(false)
  // The API gateway itself, not the address of this web app.
  const settings = [
    'OTEL_EXPORTER_OTLP_ENDPOINT=http://<sentinel-host>:8000/api/ingest',
    'OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf',
    `OTEL_EXPORTER_OTLP_HEADERS=Authorization=Bearer%20${value}`,
  ].join('\n')
  return (
    <div role="status" className="mt-4 rounded-md border border-warning/60 p-3">
      <p className="mb-2">Copy the key now, it will not be shown again. OpenTelemetry settings:</p>
      <pre className="mb-2 overflow-x-auto rounded-sm bg-page p-2 font-mono text-xs">{settings}</pre>
      <Button
        onClick={() => {
          void navigator.clipboard.writeText(settings).then(() => {
            setCopied(true)
          })
        }}
      >
        <Copy aria-hidden className="size-4" />
        {copied ? 'Copied' : 'Copy settings'}
      </Button>
    </div>
  )
}

function CreateApiKey() {
  const form = useRef<HTMLFormElement>(null)
  const create = useCreateApiKey()
  return (
    <Card className="mb-4 p-4">
      <h2 className="mb-3 font-medium">New API key</h2>
      {create.error && <ErrorPanel error={create.error} />}
      <form
        ref={form}
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          create.mutate(
            {
              name: data.get('name') as string,
              service_scope: (data.get('service_scope') as string) || null,
            },
            { onSuccess: () => form.current?.reset() },
          )
        }}
      >
        <Field label="Name">
          <Input name="name" required maxLength={100} className="w-56" />
        </Field>
        <Field label="Only for service (optional)">
          <Input
            name="service_scope"
            pattern="[-A-Za-z0-9._\/]{1,200}"
            title="Letters, digits and . _ - /"
            className="w-56"
          />
        </Field>
        <Button type="submit" variant="primary" disabled={create.isPending}>
          Create key
        </Button>
      </form>
      <p className="mt-2 text-xs text-muted">
        Telemetry sent with a key for one service is always stored under that service name.
      </p>
      {create.data && <NewKey key={create.data.id} value={create.data.key} />}
    </Card>
  )
}

export function ApiKeysPage() {
  const keys = useApiKeys()
  const revoke = useRevokeApiKey()
  return (
    <>
      <PageHeader title="API keys" subtitle="For applications that send telemetry to Sentinel" />
      <CreateApiKey />
      {revoke.error && <ErrorPanel error={revoke.error} />}
      <QueryView query={keys}>
        {(data) =>
          data.length ? (
            <Card>
              <Table head={['Name', 'Key', 'Service', 'Created', 'Last used', 'Status']}>
                {data.map((key) => (
                  <tr key={key.id} className={key.revoked_at ? 'text-muted' : ''}>
                    <Cell>{key.name}</Cell>
                    <Cell className="font-mono text-xs">{key.prefix}…</Cell>
                    <Cell>{key.service_scope ?? 'Any'}</Cell>
                    <Cell className="whitespace-nowrap">{formatDateTime(key.created_at)}</Cell>
                    <Cell className="whitespace-nowrap">
                      {key.last_used_at ? formatDateTime(key.last_used_at) : 'Never'}
                    </Cell>
                    <Cell>
                      {key.revoked_at ? (
                        `Revoked ${formatDateTime(key.revoked_at)}`
                      ) : (
                        <ConfirmButton
                          confirmLabel="Confirm: revoke"
                          onConfirm={() => {
                            revoke.mutate(key.id)
                          }}
                        >
                          Revoke
                        </ConfirmButton>
                      )}
                    </Cell>
                  </tr>
                ))}
              </Table>
            </Card>
          ) : (
            <Empty>No API keys yet.</Empty>
          )
        }
      </QueryView>
    </>
  )
}
