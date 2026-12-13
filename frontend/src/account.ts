// The logged-in account: shared state and the calls to /api/auth.
//
// The access token (15 min) lives only in memory. The refresh token is an
// httpOnly cookie the browser sends to /api/auth/refresh by itself: a reload
// restores the session from it, until the session ends (7 days after login).
import { createContext, useContext } from 'react'

export type Account = { id: number; email: string; created_at: string }

export type LoggedIn = { access_token: string; token_type: string; expires_in: number; user: Account }

export type AccountState = {
  // undefined while the saved session is being checked at start-up
  user: Account | null | undefined
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  deleteAccount: (password: string) => Promise<void>
  // fetch() in the name of the account; throws when nobody is logged in
  authorized: (url: string, init?: RequestInit) => Promise<Response>
}

export const AccountContext = createContext<AccountState>({
  user: null,
  login: async () => {},
  register: async () => {},
  logout: async () => {},
  deleteAccount: async () => {},
  authorized: async () => {
    throw new Error('Autentificare necesară.')
  },
})

export function useAccount(): AccountState {
  return useContext(AccountContext)
}

// The API's error message ("detail"), or a generic one.
export async function failure(response: Response): Promise<Error> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return new Error(body.detail)
  } catch {
    // not JSON
  }
  return new Error(`Eroare ${response.status}`)
}

export async function postCredentials(path: 'login' | 'register', email: string, password: string): Promise<LoggedIn> {
  const response = await fetch(`/api/auth/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!response.ok) throw await failure(response)
  return (await response.json()) as LoggedIn
}

// A new access token from the refresh cookie; null once the session has ended.
// Calls made at the same time share one request: the cookie works only once, so
// a second request with it would end the session.
let refreshing: Promise<LoggedIn | null> | null = null

export function refresh(): Promise<LoggedIn | null> {
  refreshing ??= requestRefresh().finally(() => {
    refreshing = null
  })
  return refreshing
}

async function requestRefresh(): Promise<LoggedIn | null> {
  const response = await fetch('/api/auth/refresh', { method: 'POST' })
  return response.ok ? ((await response.json()) as LoggedIn) : null
}

export async function logoutRequest(): Promise<void> {
  await fetch('/api/auth/logout', { method: 'POST' })
}

export async function deleteRequest(accessToken: string, password: string): Promise<void> {
  const response = await fetch('/api/auth/me', {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${accessToken}` },
    body: JSON.stringify({ password }),
  })
  if (!response.ok) throw await failure(response)
}
