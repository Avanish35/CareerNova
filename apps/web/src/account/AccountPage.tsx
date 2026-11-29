import { lazy, Suspense, useEffect, useEffectEvent, useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from '@supabase/supabase-js'
import { Link, useLocation } from 'react-router-dom'
import { callApi } from './api'
import type { Account } from './api'
import StudentProfile, { button, field } from './StudentProfile'
import { supabase } from './supabase'
import RiasecAssessment from '../riasec/RiasecAssessment'

const Phase4Pages = lazy(() => import('../phase4/Phase4Pages'))
const AdminDashboard = lazy(() => import('../dashboards/AdminDashboard'))
const CounsellorDashboard = lazy(() => import('../dashboards/CounsellorDashboard'))

type Mode = 'sign-in' | 'register' | 'reset'

const action: Record<Mode, string> = {
  'sign-in': 'Sign in',
  register: 'Register',
  reset: 'Send reset link',
}

function SignedIn({ session }: { session: Session }) {
  const pathname = useLocation().pathname.replace(/\/$/, '')
  const assessmentPage = pathname === '/account/riasec'
  const modulePage = pathname !== '/account' && !assessmentPage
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

  return (
    <div className="space-y-4">
      <div className="text-sm text-slate-700">
        <p>Role <strong className="capitalize">{account.role}</strong></p>
        <p className="break-all">Account ID <code>{account.id}</code></p>
      </div>
      {account.role === 'student' && (assessmentPage
        ? <RiasecAssessment token={session.access_token} />
        : modulePage ? <Suspense fallback={<p role="status">Loading student tools…</p>}>
          <Phase4Pages token={session.access_token} />
        </Suspense> : <>
          <nav aria-label="Student tools" className="flex flex-wrap gap-4 font-semibold text-teal-800 underline">
            <Link to="/account/dashboard">Student dashboard</Link>
            <Link to="/account/riasec">RIASEC interest explorer</Link>
            <Link to="/account/assessments">All assessments</Link>
            <Link to="/account/academics">Academic performance</Link>
            <Link to="/account/features">Feature profile</Link>
            <Link to="/account/careers">Career matches</Link>
          </nav>
          <StudentProfile token={session.access_token} />
        </>)}
      {!modulePage && !assessmentPage && account.role === 'administrator' && <Suspense fallback={<p role="status">Loading administrator tools…</p>}>
        <AdminDashboard token={session.access_token} />
      </Suspense>}
      {!modulePage && !assessmentPage && account.role === 'counsellor' && <Suspense fallback={<p role="status">Loading counsellor tools…</p>}>
        <CounsellorDashboard token={session.access_token} />
      </Suspense>}
      {(assessmentPage || modulePage) && account.role !== 'student' && (
        <p>These tools are available to student accounts.</p>
      )}
    </div>
  )
}

export default function AccountPage() {
  const [session, setSession] = useState<Session | null>()
  const [recovery, setRecovery] = useState(false)
  const [mode, setMode] = useState<Mode>('sign-in')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const recoveryPage = useLocation().pathname === '/account/recovery'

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

  return (
    <main className={`mx-auto px-4 py-8 sm:px-6 ${session && !recoveryPage ? 'max-w-6xl' : 'max-w-3xl'}`}>
      <nav className="mb-5">
        <Link className="font-semibold text-teal-800 underline" to="/">CareerNova connection status</Link>
      </nav>
      <section className="space-y-5 rounded-3xl border border-slate-200 bg-white p-6 sm:p-9">
        <h1 className="text-3xl font-semibold tracking-tight">{recoveryPage ? 'Reset password' : 'CareerNova account'}</h1>
        {!supabase ? <p>Set the Supabase project URL and publishable key in the web environment, then restart Vite.</p>
          : session === undefined ? <p role="status">Checking session…</p>
          : recoveryPage && !(recovery && session) ? (
            <p>{!message && 'Open a valid reset link in the browser where you requested it. '}
              <Link className="text-teal-800 underline" to="/account">Return to account</Link>
            </p>
          ) : session && !recoveryPage ? (
            <>
              <button className={button} disabled={busy} onClick={() => void logout()}>Sign out</button>
              <SignedIn key={session.user.id} session={session} />
            </>
          ) : (
            <form key={recoveryPage ? 'recovery' : mode} onSubmit={submit} className="max-w-md space-y-4">
              <fieldset className="space-y-4" disabled={busy}>
                {!recoveryPage && <label className="block">Email
                  <input className={field} type="email" name="email" autoComplete="email" required />
                </label>}
                {(recoveryPage || mode !== 'reset') && <label className="block">
                  {recoveryPage ? 'New password' : 'Password'}
                  <input className={field} name="password" type="password" required
                    minLength={recoveryPage || mode === 'register' ? 8 : undefined}
                    autoComplete={recoveryPage || mode === 'register' ? 'new-password' : 'current-password'} />
                </label>}
                <button className={button}>{busy ? 'Please wait…' : recoveryPage ? 'Update password' : action[mode]}</button>
              </fieldset>
            </form>
          )}
        {supabase && session === null && !recoveryPage && (
          <div className="flex flex-wrap gap-4">
            {(['sign-in', 'register', 'reset'] as const).filter((option) => option !== mode).map((option) => (
              <button key={option} type="button" disabled={busy} className="text-teal-800 underline"
                onClick={() => { setMode(option); setMessage('') }}>
                {option === 'reset' ? 'Forgot password?' : action[option]}
              </button>
            ))}
          </div>
        )}
        {message && <p role="status">{message}</p>}
      </section>
    </main>
  )
}
