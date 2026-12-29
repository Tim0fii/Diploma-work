import { create } from 'zustand'

import { type User, sessionSchema } from './schemas'

/** The access token lives only in memory; the HttpOnly refresh cookie restores it after a reload. */
interface SessionState {
  status: 'loading' | 'anonymous' | 'authenticated'
  token: string | null
  user: User | null
}

const anonymous: SessionState = { status: 'anonymous', token: null, user: null }

export const useSession = create<SessionState>()(() => ({ ...anonymous, status: 'loading' }))

export function startSession(body: unknown): void {
  const { access_token, user } = sessionSchema.parse(body)
  useSession.setState({ status: 'authenticated', token: access_token, user })
}

export function endSession(): void {
  useSession.setState(anonymous)
}
