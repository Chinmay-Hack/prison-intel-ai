import { useQueryClient } from '@tanstack/react-query'
import { CircleCheck, Eye, EyeOff, LoaderCircle } from 'lucide-react'
import { type SubmitEvent, useState } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Logo } from '@/components/logo'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { SIGN_IN_NOTICE_KEY, useLogin, useMe } from '@/features/auth/use-auth'
import { errorMessage } from '@/lib/api'
import { cn } from '@/lib/utils'

export default function LoginPage() {
  const { data: user } = useMe()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'
  if (user) return <Navigate to={from} replace />

  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.15fr_1fr]">
      <div className="flex flex-col justify-between gap-10 bg-navy-900 px-6 py-6 text-white sm:px-10 lg:px-14 lg:py-10">
        <Logo />
        <div className="max-w-xl max-lg:hidden">
          <h1 className="text-4xl leading-[1.15] font-semibold tracking-tight text-balance">
            Intelligent voice. Contextual awareness. Safer prisons.
          </h1>
          <ContextExample />
        </div>
        <p className="text-[13px] text-navy-300 max-lg:hidden">
          Prototype for the District Innovation Hackathon 2026, problem PS-07.
        </p>
      </div>
      <div className="grid place-items-center px-6 py-12">
        <LoginForm />
      </div>
    </div>
  )
}

function LoginForm() {
  const login = useLogin()
  const notice = useQueryClient().getQueryData<string>(SIGN_IN_NOTICE_KEY)
  const [showPassword, setShowPassword] = useState(false)

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    login.mutate({
      username: String(form.get('username')),
      password: String(form.get('password')),
    })
  }

  return (
    <form onSubmit={submit} className="w-full max-w-88 space-y-5">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight">Sign in</h2>
        <p className="mt-1 text-muted-foreground">Authorized officers only. Access is logged.</p>
      </div>
      {notice && !login.isError && (
        <p role="status" className="rounded-md bg-ok-soft px-3 py-2.5 text-ok">
          {notice}
        </p>
      )}
      <div className="space-y-1.5">
        <label htmlFor="username" className="block font-medium">
          Username
        </label>
        <Input
          id="username"
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          autoFocus
          required
          maxLength={64}
          className="h-11"
        />
      </div>
      <div className="space-y-1.5">
        <label htmlFor="password" className="block font-medium">
          Password
        </label>
        <div className="relative">
          <Input
            id="password"
            name="password"
            type={showPassword ? 'text' : 'password'}
            autoComplete="current-password"
            required
            maxLength={200}
            className="h-11 pr-11"
          />
          <button
            type="button"
            onClick={() => setShowPassword((shown) => !shown)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
            className="absolute inset-y-0 right-0 grid w-11 place-items-center text-muted-foreground hover:text-foreground"
          >
            {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
          </button>
        </div>
      </div>
      {login.isError && (
        <p role="alert" className="rounded-md bg-critical-soft px-3 py-2.5 text-destructive">
          {errorMessage(login.error)}
        </p>
      )}
      <Button type="submit" size="lg" disabled={login.isPending} className="w-full">
        {login.isPending && <LoaderCircle className="animate-spin" />}
        {login.isPending ? 'Signing in' : 'Sign in'}
      </Button>
    </form>
  )
}

const LINES = [
  { time: '00:14', text: 'We’re going to kill them in the final on Sunday.', marked: true },
  { time: '00:18', text: 'With that bowling? They’ll destroy you.' },
  { time: '00:21', text: 'Fine, loser washes the plates for a week.' },
]
const BARS = Array.from({ length: 72 }, (_, i) => {
  const envelope = 0.35 + 0.65 * Math.abs(Math.sin(i * 0.21) * Math.cos(i * 0.067))
  return 6 + 42 * envelope * (0.45 + 0.55 * Math.abs(Math.sin(i * 1.7)))
})

/** Shows the product's core idea: the same words mean different things in context. */
function ContextExample() {
  return (
    <figure className="mt-10 rounded-lg bg-navy-800 p-5">
      <div aria-hidden className="flex h-12 items-center gap-0.75">
        {BARS.map((height, i) => (
          <span
            key={i}
            style={{ height }}
            className={cn(
              'flex-1 rounded-full',
              i >= 10 && i < 28 ? 'bg-[#7ea6fa]' : 'bg-navy-600/70',
            )}
          />
        ))}
      </div>
      <ul className="mt-5 space-y-2 text-[15px]">
        {LINES.map(({ time, text, marked }) => (
          <li key={time} className="flex gap-4">
            <span className="pt-0.5 font-mono text-[13px] text-navy-300">{time}</span>
            <span className={marked ? 'text-white' : 'text-navy-200'}>{text}</span>
          </li>
        ))}
      </ul>
      <figcaption className="mt-5 flex items-start gap-2 border-t border-white/10 pt-4 text-navy-200">
        <CircleCheck aria-hidden className="mt-0.5 size-4 shrink-0 text-[#6fd39b]" />
        <span>
          <span className="font-medium text-white">Strong words about cricket. An officer decides.</span> Fictional
          example.
        </span>
      </figcaption>
    </figure>
  )
}
