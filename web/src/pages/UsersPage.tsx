import { useRef, useState } from 'react'

import { useCreateUser, useUpdateUser, useUsers } from '../api/queries'
import { type Role, type User, roleSchema } from '../api/schemas'
import { useSession } from '../api/session'
import {
  Button,
  Card,
  Cell,
  ConfirmButton,
  ErrorPanel,
  Field,
  Input,
  PageHeader,
  QueryView,
  Select,
  Table,
} from '../components/ui'
import { formatDateTime } from '../lib/format'

const MIN_PASSWORD = 10

function RoleOptions() {
  return roleSchema.options.map((role) => <option key={role}>{role}</option>)
}

function CreateUser() {
  const form = useRef<HTMLFormElement>(null)
  const create = useCreateUser()
  const [role, setRole] = useState<Role>('viewer')
  return (
    <Card className="mb-4 p-4">
      <h2 className="mb-3 font-medium">New user</h2>
      {create.error && <ErrorPanel error={create.error} />}
      <form
        ref={form}
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          create.mutate(
            { email: data.get('email') as string, password: data.get('password') as string, role },
            { onSuccess: () => form.current?.reset() },
          )
        }}
      >
        <Field label="E-mail">
          <Input name="email" type="email" autoComplete="off" required className="w-64" />
        </Field>
        <Field label={`Password (min. ${MIN_PASSWORD} characters)`}>
          <Input
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={MIN_PASSWORD}
            required
            className="w-56"
          />
        </Field>
        <Field label="Role">
          <Select
            value={role}
            onChange={(event) => {
              setRole(roleSchema.parse(event.target.value))
            }}
          >
            <RoleOptions />
          </Select>
        </Field>
        <Button type="submit" variant="primary" disabled={create.isPending}>
          Create user
        </Button>
      </form>
    </Card>
  )
}

function ResetPassword({ user, onDone }: { user: User; onDone: () => void }) {
  const update = useUpdateUser()
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault()
        const password = new FormData(event.currentTarget).get('password') as string
        update.mutate({ id: user.id, password }, { onSuccess: onDone })
      }}
    >
      <Input
        name="password"
        type="password"
        autoComplete="new-password"
        aria-label={`New password for ${user.email}`}
        placeholder="New password"
        minLength={MIN_PASSWORD}
        required
        autoFocus
        className="w-40"
      />
      <Button type="submit" variant="primary" disabled={update.isPending}>
        Save
      </Button>
      <Button onClick={onDone}>Cancel</Button>
      {update.error && <span role="alert">{update.error.message}</span>}
    </form>
  )
}

export function UsersPage() {
  const users = useUsers()
  const update = useUpdateUser()
  const me = useSession((session) => session.user?.id)
  const [resetting, setResetting] = useState<string | null>(null)
  return (
    <>
      <PageHeader title="Users" />
      <CreateUser />
      {update.error && <ErrorPanel error={update.error} />}
      <QueryView query={users}>
        {(data) => (
          <Card>
            <Table head={['E-mail', 'Role', 'Status', 'Last login', 'Actions']}>
              {data.map((user) => (
                <tr key={user.id} className={user.is_active ? '' : 'text-muted'}>
                  <Cell>{user.email}</Cell>
                  <Cell>
                    <Select
                      aria-label={`Role of ${user.email}`}
                      value={user.role}
                      // Admins cannot demote or deactivate themselves, so one always remains.
                      disabled={user.id === me || update.isPending}
                      onChange={(event) => {
                        update.mutate({ id: user.id, role: roleSchema.parse(event.target.value) })
                      }}
                    >
                      <RoleOptions />
                    </Select>
                  </Cell>
                  <Cell>{user.is_active ? 'Active' : 'Deactivated'}</Cell>
                  <Cell className="whitespace-nowrap">
                    {user.last_login_at ? formatDateTime(user.last_login_at) : 'Never'}
                  </Cell>
                  <Cell>
                    {resetting === user.id ? (
                      <ResetPassword
                        user={user}
                        onDone={() => {
                          setResetting(null)
                        }}
                      />
                    ) : (
                      <div className="flex gap-2">
                        <Button
                          onClick={() => {
                            setResetting(user.id)
                          }}
                        >
                          Reset password
                        </Button>
                        {user.is_active ? (
                          <ConfirmButton
                            confirmLabel="Confirm: end all sessions"
                            disabled={user.id === me}
                            onConfirm={() => {
                              update.mutate({ id: user.id, is_active: false })
                            }}
                          >
                            Deactivate
                          </ConfirmButton>
                        ) : (
                          <Button
                            onClick={() => {
                              update.mutate({ id: user.id, is_active: true })
                            }}
                          >
                            Activate
                          </Button>
                        )}
                      </div>
                    )}
                  </Cell>
                </tr>
              ))}
            </Table>
          </Card>
        )}
      </QueryView>
    </>
  )
}
