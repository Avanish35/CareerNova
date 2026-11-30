import { lazy, Suspense, useEffect, useEffectEvent, useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Link, NavLink, Navigate, useLocation } from 'react-router-dom'
import { callApi } from './api'
import type { Account } from './api'
import StudentProfile, { button } from './StudentProfile'
import { supabase } from './supabase'
import RiasecAssessment from '../riasec/RiasecAssessment'
import hero from '../career-hero.webp'

const Phase4Pages = lazy(() => import('../phase4/Phase4Pages'))
const AdminDashboard = lazy(() => import('../dashboards/AdminDashboard'))
const CounsellorDashboard = lazy(() => import('../dashboards/CounsellorDashboard'))

type Mode = 'sign-in' | 'register' | 'reset'

const action: Record<Mode, string> = {
  'sign-in': 'Sign in',
  register: 'Register',
  reset: 'Send reset link',
}

const authCopy: Record<Mode | 'recovery', { title: string; description: string }> = {
  'sign-in': { title: 'Welcome back', description: 'Sign in to continue exploring your career matches and roadmap.' },
  register: { title: 'Create your account', description: 'Start exploring careers that fit your interests, strengths, and goals.' },
  reset: { title: 'Forgot your password?', description: 'Enter your email address to request a password reset link.' },
  recovery: { title: 'Reset your password', description: 'Choose a new password for your CareerNova account.' },
}

const authField = 'mt-2 w-full rounded-xl border border-[#b5beb0] bg-white px-4 py-3 text-[#19362c] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#476344]'
const authLink = 'font-semibold text-[#315643] underline underline-offset-4 hover:text-[#19362c] disabled:opacity-60'

const studentPages = [
  ['dashboard', 'Dashboard'],
  ['assessments', 'Assessments'],
  ['riasec', 'Interest explorer'],
  ['academics', 'Academics'],
  ['features', 'Feature profile'],
  ['careers', 'Career matches'],
  ['profile', 'Profile and permissions'],
] as const

function SignedIn({ session }: { session: Session }) {
  const pathname = useLocation().pathname.replace(/\/$/, '')
  const assessmentPage = pathname === '/account/riasec'
  const accountHome = pathname === '/account'
  const modulePage = !accountHome && pathname !== '/account/profile' && !assessmentPage
  const [account, setAccount] = useState<Account>()
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const loadAccount = useEffectEvent((signal: AbortSignal) =>
    callApi<Account>(session.access_token, 'POST', '/me', undefined, signal),
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadAccount(controller.signal)
      .then(({ data }) => { if (!controller.signal.aborted) setAccount(data) })
      .catch(() => { if (!controller.signal.aborted) setLoadError(true) })
    return () => controller.abort()
  }, [attempt])

  if (!account) return (
    <div role="status" className="space-y-2">
      <p>{loadError ? 'CareerNova could not load your account. Check the API and database.' : 'Loading account…'}</p>
      {loadError && <button className={button} onClick={() => {
        setLoadError(false)
        setAttempt((value) => value + 1)
      }}>Try again</button>}
    </div>
  )

  if (account.role === 'student' && accountHome) return <Navigate replace to="/account/dashboard" />
  if (account.role !== 'student' && pathname === '/account/profile') return <Navigate replace to="/account" />

  return (
    <div className="space-y-6">
      {account.role === 'student' && (
        <nav aria-label="Student tools" className="workspace-nav flex flex-wrap gap-1.5 rounded-2xl border border-[#dcded0] bg-[#fffef9] p-2">
          {studentPages.map(([path, title]) => (
            <NavLink key={path} to={`/account/${path}`} className="rounded-xl px-3 py-2.5 text-sm font-semibold">
              {title}
            </NavLink>
          ))}
        </nav>
      )}
      {account.role === 'student' && (assessmentPage
        ? <RiasecAssessment token={session.access_token} />
        : modulePage ? <Suspense fallback={<p role="status">Loading student tools…</p>}>
          <Phase4Pages token={session.access_token} />
        </Suspense> : <StudentProfile token={session.access_token} />)}
      {!modulePage && !assessmentPage && account.role === 'administrator' && <Suspense fallback={<p role="status">Loading administrator tools…</p>}>
        <AdminDashboard token={session.access_token} />
      </Suspense>}
      {!modulePage && !assessmentPage && account.role === 'counsellor' && <Suspense fallback={<p role="status">Loading counsellor tools…</p>}>
        <CounsellorDashboard token={session.access_token} />
      </Suspense>}
      {(assessmentPage || modulePage) && account.role !== 'student' && (
        <p>These tools are available to student accounts.</p>
      )}
      <details className="border-t border-[#dcded0] pt-4 text-sm text-slate-700">
        <summary className="w-fit cursor-pointer font-semibold">Account details</summary>
        <p className="mt-2">Role <strong className="capitalize">{account.role}</strong></p>
        <p className="break-all">Account ID <code>{account.id}</code></p>
      </details>
    </div>
  )
}

export default function AccountPage() {
  const [session, setSession] = useState<Session | null>()
  const [recovery, setRecovery] = useState(false)
  const { pathname, search } = useLocation()
  const [mode, setMode] = useState<Mode>(() =>
    new URLSearchParams(search).get('mode') === 'register' ? 'register' : 'sign-in',
  )
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const recoveryPage = pathname === '/account/recovery'

  useEffect(() => {
    if (!supabase) return
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, nextSession) => {
      setSession(nextSession)
      if (event === 'PASSWORD_RECOVERY') setRecovery(true)
      if (event === 'SIGNED_OUT') setRecovery(false)
    })
    return () => subscription.unsubscribe()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!supabase) return
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email') ?? '').trim()
    const password = String(form.get('password') ?? '')
    setMessage('')
    setBusy(true)
    try {
      if (recoveryPage && recovery && session) {
        const { error } = await supabase.auth.updateUser({ password })
        if (error) throw error
        setRecovery(false)
        const { error: signOutError } = await supabase.auth.signOut()
        setMessage(signOutError
          ? 'Password updated. Use your account page to sign out of the current session.'
          : 'Password updated. Return to sign in with your new password.')
      } else if (mode === 'register') {
        const { data, error } = await supabase.auth.signUp({
          email, password, options: { emailRedirectTo: `${window.location.origin}/account` },
        })
        if (error) throw error
        if (!data.session) setMessage('If registration can proceed, check your email for a confirmation link.')
      } else if (mode === 'reset') {
        const { error } = await supabase.auth.resetPasswordForEmail(email, {
          redirectTo: `${window.location.origin}/account/recovery`,
        })
        if (error) throw error
        setMessage('If the account exists, a reset link will be sent. Open it in this browser.')
      } else {
        const { error } = await supabase.auth.signInWithPassword({ email, password })
        if (error) throw error
      }
    } catch {
      setMessage('The request failed. Check your details and try again.')
    } finally {
      setBusy(false)
    }
  }

  async function logout() {
    if (!supabase) return
    setBusy(true)
    setMessage('')
    try {
      const { error } = await supabase.auth.signOut({ scope: 'local' })
      if (error) throw error
    } catch {
      setMessage('Could not sign out. Try again.')
    } finally {
      setBusy(false)
    }
  }

  if (session && !recoveryPage) return (
    <div className="workspace-theme min-h-screen">
      <header className="border-b border-[#dcded0]">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-4 sm:px-8">
          <Link to="/" className="flex items-center gap-2.5 text-xl font-bold tracking-tight">
            <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-[#19362c] text-xl text-[#e3ecb2]">✦</span>
            CareerNova
          </Link>
          <button className="rounded-full border border-[#b5beb0] px-4 py-2 text-sm font-semibold hover:bg-[#e9ecdc] disabled:opacity-60" disabled={busy} onClick={() => void logout()}>Sign out</button>
        </nav>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-9">
        <h1 className="sr-only">CareerNova account</h1>
        {message && <p className="mb-4" role="status">{message}</p>}
        <SignedIn key={session.user.id} session={session} />
      </main>
    </div>
  )

  const copy = authCopy[recoveryPage ? 'recovery' : mode]

  return (
    <div className="min-h-screen bg-[#faf8f0] text-[#19362c]">
      <header className="border-b border-[#dcded0]">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-9">
          <Link to="/" className="flex items-center gap-2.5 text-xl font-bold tracking-tight">
            <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-[#19362c] text-xl text-[#e3ecb2]">✦</span>
            CareerNova
          </Link>
          <Link to="/" className="text-sm font-semibold hover:underline"><span aria-hidden="true">← </span>Back to home</Link>
        </nav>
      </header>
      <main className="mx-auto grid max-w-6xl gap-5 px-4 py-7 sm:px-8 sm:py-12 md:grid-cols-2">
        <section aria-labelledby="auth-title" className="flex min-w-0 flex-col justify-center gap-6 rounded-[1.75rem] border border-[#dcded0] bg-[#fffef9] px-5 py-9 sm:p-10 lg:p-12">
          <div>
            <h1 id="auth-title" className="font-serif text-[clamp(2.4rem,5vw,3.75rem)] leading-none tracking-tight">{copy.title}</h1>
            <p className="mt-4 max-w-sm leading-relaxed text-[#44564a]">{copy.description}</p>
          </div>
          {!supabase ? <p>Set the Supabase project URL and publishable key in the web environment, then restart Vite.</p>
            : session === undefined ? <p role="status">Checking session…</p>
            : recoveryPage && !(recovery && session) ? (
              <p>{!message && 'Open a valid reset link in the browser where you requested it. '}
                <Link className={authLink} to="/account">Return to sign in</Link>
              </p>
            ) : (
              <form key={recoveryPage ? 'recovery' : mode} onSubmit={submit} className="max-w-md space-y-4">
                <fieldset className="space-y-4" disabled={busy}>
                  {!recoveryPage && <label className="block">Email
                    <input className={authField} type="email" name="email" autoComplete="email" required />
                  </label>}
                  {(recoveryPage || mode !== 'reset') && <label className="block">
                    {recoveryPage ? 'New password' : 'Password'}
                    <input className={authField} name="password" type="password" required
                      minLength={recoveryPage || mode === 'register' ? 8 : undefined}
                      autoComplete={recoveryPage || mode === 'register' ? 'new-password' : 'current-password'} />
                  </label>}
                  {mode === 'register' && !recoveryPage && <p className="text-sm text-[#44564a]">Use at least 8 characters.</p>}
                  <button className="w-full rounded-full bg-[#19362c] px-6 py-3.5 font-semibold text-white hover:bg-[#315643] disabled:opacity-60">
                    {busy ? 'Please wait…' : recoveryPage ? 'Update password' : action[mode]}
                  </button>
                </fieldset>
              </form>
            )}
          {supabase && session === null && !recoveryPage && (
            <div className="flex flex-wrap gap-x-5 gap-y-3 border-t border-[#dcded0] pt-5 text-sm">
              {(['sign-in', 'register', 'reset'] as const).filter((option) => option !== mode).map((option) => (
                <button key={option} type="button" disabled={busy} className={authLink}
                  onClick={() => { setMode(option); setMessage('') }}>
                  {option === 'reset' ? 'Forgot password?' : action[option]}
                </button>
              ))}
            </div>
          )}
          {message && <p role="status" className="rounded-xl bg-[#e9ecdc] p-4 text-sm leading-relaxed">{message}</p>}
        </section>
        <div className="relative hidden min-h-[34rem] overflow-hidden rounded-[1.75rem] bg-[#19362c] md:block">
          <img src={hero} alt="" className="absolute inset-0 size-full object-cover" />
          <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-[#10271e] to-transparent px-8 pt-24 pb-9 lg:px-10">
            <p className="max-w-[13ch] font-serif text-4xl leading-[1.05] tracking-tight text-white lg:text-5xl">
              Find a direction <em className="text-[#e3ecb2]">that fits you.</em>
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
