import { useEffect, useEffectEvent, useState } from 'react'
import type { FormEvent } from 'react'
import { callApi, httpStatus } from './api'
import type { Consent, Mark, Profile } from './api'

export const button = 'rounded-full bg-teal-800 px-5 py-2.5 font-semibold text-white hover:bg-teal-900 disabled:opacity-60'
export const field = 'w-full rounded-lg border border-slate-400 bg-white px-3 py-2'
const secondary = 'rounded-lg border border-slate-400 px-3 py-2 text-slate-800 disabled:opacity-60'
const blankMark: Mark = { subject: '', marks: '', maximum_marks: '' }
const initial: Profile = { grade: 9, board: '', stream: null, interests: [], marks: [] }

function ProfileEditor({ token }: { token: string }) {
  const [profile, setProfile] = useState(initial)
  const [interests, setInterests] = useState('')
  const [state, setState] = useState<'loading' | 'ready' | 'error' | 'saving'>('loading')
  const [message, setMessage] = useState('')
  const [attempt, setAttempt] = useState(0)
  const loadProfile = useEffectEvent((signal: AbortSignal) =>
    callApi<Profile>(token, 'GET', '/me/profile', undefined, signal),
  )

  useEffect(() => {
    const controller = new AbortController()
    void loadProfile(controller.signal)
      .then(({ data }) => {
        if (controller.signal.aborted) return
        setProfile(data)
        setInterests(data.interests.join('\n'))
        setState('ready')
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState(httpStatus(error) === 404 ? 'ready' : 'error')
      })
    return () => controller.abort()
  }, [attempt])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setState('saving')
    setMessage('')
    try {
      const { data } = await callApi<Profile>(token, 'PUT', '/me/profile', {
        grade: profile.grade,
        board: profile.board,
        stream: profile.stream?.trim() || null,
        interests: interests.split('\n').map((value) => value.trim()).filter(Boolean),
        marks: profile.marks,
      })
      setProfile(data)
      setMessage('Profile saved.')
    } catch (error) {
      setMessage(httpStatus(error) === 422
        ? 'Check that subjects are unique, marks are within range, and you have entered at most 12 interests.'
        : 'The profile could not be saved. Check your sign-in and consent status, then try again.')
    } finally {
      setState('ready')
    }
  }

  function updateMark(index: number, key: keyof Mark, value: string) {
    setProfile((current) => ({
      ...current,
      marks: current.marks.map((mark, position) => position === index ? { ...mark, [key]: value } : mark),
    }))
  }

  if (state === 'loading') return <p role="status">Loading profile…</p>
  if (state === 'error') return (
    <div role="status" className="space-y-2">
      <p>The profile could not be loaded.</p>
      <button className={secondary} onClick={() => { setState('loading'); setAttempt((value) => value + 1) }}>
        Try again
      </button>
    </div>
  )

  return (
    <form onSubmit={save}>
      <fieldset disabled={state === 'saving'} className="space-y-4">
        <legend className="mb-3 text-xl font-semibold">Student profile</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">Class
            <select className={field} value={profile.grade} onChange={(event) => {
              const grade = Number(event.target.value)
              setProfile({ ...profile, grade, stream: grade >= 11 ? profile.stream : null })
            }}>
              {[9, 10, 11, 12].map((grade) => <option key={grade}>{grade}</option>)}
            </select>
          </label>
          <label className="block">Educational board
            <input className={field} required maxLength={80} value={profile.board}
              onChange={(event) => setProfile({ ...profile, board: event.target.value })} />
          </label>
        </div>
        {profile.grade >= 11 && <label className="block">Stream (optional)
          <input className={field} maxLength={80} value={profile.stream ?? ''}
            onChange={(event) => setProfile({ ...profile, stream: event.target.value })} />
        </label>}
        <label className="block">Educational interests (one per line)
          <textarea className={field} rows={3} maxLength={972} value={interests}
            onChange={(event) => setInterests(event.target.value)} />
        </label>
        <div className="space-y-3">
          <h2 className="font-semibold">Subject marks</h2>
          {profile.marks.map((mark, index) => (
            <fieldset key={index} className="grid items-end gap-2 rounded-lg border border-slate-200 p-3 sm:grid-cols-4">
              <legend className="px-1">Subject {index + 1}</legend>
              <label>Subject
                <input className={field} required maxLength={80} value={mark.subject}
                  onChange={(event) => updateMark(index, 'subject', event.target.value)} />
              </label>
              <label>Marks
                <input className={field} type="number" required min="0" step="0.01" max={mark.maximum_marks || 99999.99}
                  value={mark.marks} onChange={(event) => updateMark(index, 'marks', event.target.value)} />
              </label>
              <label>Maximum
                <input className={field} type="number" required min="0.01" step="0.01" max="99999.99"
                  value={mark.maximum_marks} onChange={(event) => updateMark(index, 'maximum_marks', event.target.value)} />
              </label>
              <button type="button" className={secondary} aria-label={`Remove subject ${index + 1}`}
                onClick={() => setProfile({ ...profile, marks: profile.marks.filter((_, position) => position !== index) })}>
                Remove
              </button>
            </fieldset>
          ))}
          <button type="button" className={secondary} disabled={profile.marks.length >= 20}
            onClick={() => setProfile({ ...profile, marks: [...profile.marks, blankMark] })}>Add subject</button>
        </div>
        <button className={button}>{state === 'saving' ? 'Saving…' : 'Save profile'}</button>
      </fieldset>
      {message && <p className="mt-3" role="status">{message}</p>}
    </form>
  )
}

export default function StudentProfile({ token }: { token: string }) {
  const [consent, setConsent] = useState<Consent>()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    void callApi<Consent>(token, 'GET', '/me/consent', undefined, controller.signal)
      .then(({ data }) => { if (!controller.signal.aborted) setConsent(data) })
      .catch(() => { if (!controller.signal.aborted) setMessage('Consent status could not be loaded.') })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [token])

  async function changeConsent(purpose?: 'student_assent' | 'research_preference') {
    setBusy(true)
    setMessage('')
    try {
      const { data } = purpose && consent
        ? await callApi<Consent>(token, 'POST', '/me/consent', { purpose, granted: !consent[purpose] })
        : await callApi<Consent>(token, 'GET', '/me/consent')
      setConsent(data)
    } catch {
      setMessage('Consent status could not be updated. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-7">
      <section aria-labelledby="consent-title" className="space-y-3 rounded-xl border border-slate-200 p-4">
        <h2 id="consent-title" className="text-xl font-semibold">Profile permissions</h2>
        {consent && <>
          <p>CareerNova stores your class, board, stream, interests and marks for career guidance.
            You can withdraw your assent here. Ask your programme administrator about access or deletion.</p>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={consent.student_assent} disabled={busy}
              onChange={() => void changeConsent('student_assent')} />
            I agree to store my educational profile for career guidance.
          </label>
          <label className="flex items-start gap-2">
            <input type="checkbox" className="mt-1" checked={consent.research_preference} disabled={busy}
              onChange={() => void changeConsent('research_preference')} />
            I am interested in being asked separately about research participation.
          </label>
          <p role="status">Guardian authorisation {consent.guardian_authorisation ? 'recorded' : 'pending'}.</p>
        </>}
        {message && <p role="status">{message}</p>}
        <button type="button" className={secondary} disabled={busy} onClick={() => void changeConsent()}>
          {busy ? 'Checking permissions…' : 'Refresh permissions'}
        </button>
      </section>
      {consent?.student_assent && consent.guardian_authorisation && <ProfileEditor token={token} />}
    </div>
  )
}
