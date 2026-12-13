import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  AccountContext,
  deleteRequest,
  logoutRequest,
  postCredentials,
  refresh,
  type Account,
  type AccountState,
  type LoggedIn,
} from '@/account'

// Holds the account and keeps its access token fresh: renewed a minute before it
// expires, for as long as the session lasts.
function AccountProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Account | null | undefined>(undefined)
  const token = useRef<string | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const signedOut = useCallback(() => {
    if (timer.current) clearTimeout(timer.current)
    token.current = null
    setUser(null)
  }, [])

  const signedIn = useCallback(
    function keepSignedIn(session: LoggedIn) {
      token.current = session.access_token
      setUser(session.user)
      if (timer.current) clearTimeout(timer.current)
      timer.current = setTimeout(
        () => {
          refresh().then((next) => (next ? keepSignedIn(next) : signedOut()))
        },
        Math.max(30, session.expires_in - 60) * 1000,
      )
    },
    [signedOut],
  )

  // At start-up: is there still an open session in the refresh cookie?
  useEffect(() => {
    refresh()
      .then((session) => (session ? signedIn(session) : signedOut()))
      .catch(signedOut)
    return () => {
      if (timer.current) clearTimeout(timer.current)
    }
  }, [signedIn, signedOut])

  const value = useMemo<AccountState>(
    () => ({
      user,
      login: async (email, password) => signedIn(await postCredentials('login', email, password)),
      register: async (email, password) => signedIn(await postCredentials('register', email, password)),
      logout: async () => {
        await logoutRequest()
        signedOut()
      },
      deleteAccount: async (password) => {
        if (!token.current) throw new Error('Autentificare necesară.')
        await deleteRequest(token.current, password)
        signedOut()
      },
    }),
    [user, signedIn, signedOut],
  )

  return <AccountContext.Provider value={value}>{children}</AccountContext.Provider>
}

export default AccountProvider
