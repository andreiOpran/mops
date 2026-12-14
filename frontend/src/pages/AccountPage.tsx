import { useState, type FormEvent } from 'react'
import { LogOut, Trash2, UserRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ErrorMessage, LoadingCard } from '@/components/common'
import { useAccount } from '@/account'
import { cn } from '@/lib/utils'

function Field({
  id,
  label,
  type,
  autoComplete,
  value,
  onChange,
}: {
  id: string
  label: string
  type: 'email' | 'password'
  autoComplete: string
  value: string
  onChange: (value: string) => void
}) {
  return (
    <div className="grid gap-1.5">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {label}
      </Label>
      <Input
        id={id}
        type={type}
        autoComplete={autoComplete}
        required
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-11"
      />
    </div>
  )
}

function SignIn() {
  const { login, register } = useAccount()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await (mode === 'login' ? login(email, password) : register(email, password))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader className="space-y-4">
        <div className="flex rounded-lg bg-muted p-1" role="tablist">
          {(['login', 'register'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => {
                setMode(m)
                setError(null)
              }}
              className={cn(
                'flex-1 rounded-md px-3 py-1.5 text-sm transition-colors',
                mode === m ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {m === 'login' ? 'Autentificare' : 'Cont nou'}
            </button>
          ))}
        </div>
        <CardDescription>Contul păstrează liniile și stațiile tale favorite.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4">
          <Field id="email" label="E-mail" type="email" autoComplete="email" value={email} onChange={setEmail} />
          <Field
            id="password"
            label={mode === 'register' ? 'Parolă (cel puțin 8 caractere)' : 'Parolă'}
            type="password"
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            value={password}
            onChange={setPassword}
          />
          {error && <ErrorMessage>{error}</ErrorMessage>}
          <Button type="submit" className="h-11 w-full" disabled={busy}>
            {mode === 'login' ? 'Intră în cont' : 'Creează contul'}
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

function Profile() {
  const { user, logout, deleteAccount } = useAccount()
  const [confirming, setConfirming] = useState(false)
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  if (!user) return null

  async function onDelete(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await deleteAccount(password)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row items-center gap-3">
          <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-muted">
            <UserRound className="size-5" />
          </span>
          <div className="min-w-0">
            <CardTitle className="truncate text-base">{user.email}</CardTitle>
            <CardDescription>
              Cont creat pe {new Date(user.created_at).toLocaleDateString('ro-RO', { dateStyle: 'long' })}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <Button variant="outline" className="h-10 w-full" onClick={() => logout()}>
            <LogOut />
            Deconectare
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Șterge contul</CardTitle>
          <CardDescription>Contul și toate datele lui se șterg definitiv.</CardDescription>
        </CardHeader>
        <CardContent>
          {confirming ? (
            <form onSubmit={onDelete} className="space-y-4">
              <Field
                id="delete-password"
                label="Confirmă cu parola"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={setPassword}
              />
              {error && <ErrorMessage>{error}</ErrorMessage>}
              <div className="grid grid-cols-2 gap-2">
                <Button type="button" variant="outline" className="h-10" onClick={() => {
                    setConfirming(false)
                    setPassword('')
                    setError(null)
                  }}>
                  Renunță
                </Button>
                <Button type="submit" variant="destructive" className="h-10" disabled={busy}>
                  <Trash2 />
                  Șterge
                </Button>
              </div>
            </form>
          ) : (
            <Button variant="destructive" className="h-10 w-full" onClick={() => setConfirming(true)}>
              <Trash2 />
              Șterge contul
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

function AccountPage() {
  const { user } = useAccount()
  return (
    <div className="mx-auto max-w-md space-y-4 py-2 sm:py-8">
      <h1 className="text-xl font-semibold tracking-tight">Cont</h1>
      {user === undefined ? <LoadingCard /> : user ? <Profile /> : <SignIn />}
    </div>
  )
}

export default AccountPage
