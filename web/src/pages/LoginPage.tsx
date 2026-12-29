import { useMutation } from '@tanstack/react-query'
import { Navigate, useLocation } from 'react-router'
import { z } from 'zod'

import { login } from '../api/client'
import { useSession } from '../api/session'
import { Button, Card, ErrorPanel, Field, Input } from '../components/ui'

const locationState = z.object({ from: z.string() })

export function LoginPage() {
  const status = useSession((session) => session.status)
  const state = locationState.safeParse(useLocation().state)
  const attempt = useMutation({
    mutationFn: (form: FormData) =>
      login(z.string().parse(form.get('email')), z.string().parse(form.get('password'))),
  })
  if (status === 'authenticated') {
    return <Navigate to={state.success ? state.data.from : '/'} replace />
  }
  return (
    <main className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm p-6">
        <h1 className="text-xl font-semibold">Sentinel</h1>
        <p className="mt-1 mb-5 text-muted">Observability and incident management</p>
        {attempt.error && <ErrorPanel error={attempt.error} />}
        <form
          className="flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            attempt.mutate(new FormData(event.currentTarget))
          }}
        >
          <Field label="E-mail">
            <Input name="email" type="email" autoComplete="username" required autoFocus />
          </Field>
          <Field label="Password">
            <Input name="password" type="password" autoComplete="current-password" required />
          </Field>
          <Button type="submit" variant="primary" disabled={attempt.isPending}>
            Log in
          </Button>
        </form>
      </Card>
    </main>
  )
}
