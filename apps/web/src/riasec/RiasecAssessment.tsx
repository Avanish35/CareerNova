import { useEffect, useEffectEvent, useState } from 'react'
import { Link } from 'react-router-dom'
import { callApi, httpStatus } from '../account/api'
import { button } from '../account/StudentProfile'

type Score = { raw: number; count: number; normalized: number }
type Assessment = {
  title: string
  version: string
  demonstration: boolean
  attribution: string
  source_url: string
  license_url: string
  questions: { id: string; prompt: string; demonstration: boolean }[]
  attempt_id: string | null
  answers: Record<string, number>
  scores: Record<string, Score> | null
  scoring_version: string | null
}

const dimensions = [
  ['R', 'Realistic'], ['I', 'Investigative'], ['A', 'Artistic'],
  ['S', 'Social'], ['E', 'Enterprising'], ['C', 'Conventional'],
]
const choices = ['Strongly dislike', 'Dislike', 'Neutral', 'Like', 'Strongly like']
const secondary = 'rounded-lg border border-slate-400 px-4 py-2 font-semibold disabled:opacity-50'
const endpoint = '/riasec'

function firstUnanswered(assessment: Assessment) {
  const index = assessment.questions.findIndex(({ id }) => !(id in assessment.answers))
  return index === -1 ? assessment.questions.length - 1 : index
}

function scoresView(scores: Record<string, Score>) {
  return (
    <section aria-labelledby="riasec-scores">
      <h3 id="riasec-scores" className="text-xl font-semibold">Your interest profile</h3>
      <p className="mt-2 text-slate-700">A higher score means you liked more activities in that category.</p>
      <ul className="mt-4 space-y-4">
        {dimensions.map(([code, label]) => (
          <li key={code}>
            <div className="flex justify-between gap-3">
              <span>{label}</span>
              <span>{scores[code].normalized} / 100</span>
            </div>
            <meter className="block h-4 w-full accent-teal-700" aria-label={label}
              min={0} max={100} value={scores[code].normalized} />
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function RiasecAssessment({ token }: { token: string }) {
  const [assessment, setAssessment] = useState<Assessment>()
  const [index, setIndex] = useState(0)
  const [retry, setRetry] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = useEffectEvent((signal: AbortSignal) =>
    callApi<Assessment>(token, 'GET', endpoint, undefined, signal)
  )

  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal).then(({ data }) => {
      if (controller.signal.aborted) return
      setAssessment(data)
      setIndex(firstUnanswered(data))
    }).catch((failure: unknown) => {
      if (controller.signal.aborted) return
      setError(httpStatus(failure) === 403
        ? 'Student assent and guardian authorisation are required. Check your profile permissions.'
        : 'The assessment could not be loaded. Try again.')
    })
    return () => controller.abort()
  }, [retry])

  const question = assessment?.questions[index]
  const attemptPath = assessment?.attempt_id ? `${endpoint}/attempts/${assessment.attempt_id}` : null

  async function changeAssessment(action: 'start' | 'submit') {
    if (action === 'submit' && !attemptPath) return
    setBusy(true)
    setError('')
    try {
      const path = action === 'start' ? `${endpoint}/attempts` : `${attemptPath}/submit`
      const { data } = await callApi<Assessment>(token, 'POST', path)
      setAssessment(data)
      setIndex(firstUnanswered(data))
    } catch {
      setError(action === 'start' ? 'Could not start the assessment. Try again.'
        : 'Could not submit. Check your connection or reload to retrieve your saved result.')
    } finally {
      setBusy(false)
    }
  }

  async function save(rating: number) {
    if (!attemptPath || !question) return
    const id = question.id
    setBusy(true)
    setError('')
    try {
      await callApi(token, 'PUT', `${attemptPath}/answers/${id}`, { rating })
      setAssessment((current) => current && ({ ...current, answers: { ...current.answers, [id]: rating } }))
    } catch {
      setError('Your answer was not confirmed. Select it again to retry, or reload to retrieve the saved answers.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="space-y-5" aria-label="RIASEC assessment">
      <Link to="/account/profile" className="font-semibold text-teal-800 underline">Back to profile and permissions</Link>
      <h2 className="text-2xl font-semibold">{assessment?.title ?? 'RIASEC interest explorer'}</h2>
      {assessment?.demonstration && <p className="rounded-lg bg-amber-50 p-3 text-amber-950">
        Demonstration assessment. These activities are for exploration and have not been validated as a psychological instrument.
      </p>}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      {!assessment ? (error
        ? <button className={secondary} onClick={() => { setError(''); setRetry((count) => count + 1) }}>Try again</button>
        : <p role="status">Loading assessment…</p>
      ) : assessment.scores ? scoresView(assessment.scores)
        : !attemptPath ? (
          <>
            <p>Rate how much you would like to do each of the {assessment.questions.length} activities.
              Your answers are saved as you go, and your scores are stored when you submit.</p>
            <button className={button} disabled={busy} onClick={() => void changeAssessment('start')}>
              {busy ? 'Starting…' : 'Start assessment'}
            </button>
          </>
        ) : question && (
          <>
            <div>
              <p id="riasec-progress">{Object.keys(assessment.answers).length} of {assessment.questions.length} answers saved</p>
              <progress className="w-full accent-teal-700" aria-labelledby="riasec-progress"
                max={assessment.questions.length} value={Object.keys(assessment.answers).length} />
            </div>
            <fieldset disabled={busy} className="space-y-2">
              <legend className="mb-3 text-lg font-semibold">
                <span className="block text-sm font-normal text-slate-700">
                  Question {index + 1} of {assessment.questions.length}{question.demonstration && ' · Demonstration item'}
                </span>
                {question.prompt}
              </legend>
              {choices.map((choice, position) => (
                <label key={choice} className="flex items-center gap-3 rounded-lg border border-slate-300 p-3">
                  <input type="radio" name={question.id} value={position + 1}
                    checked={assessment.answers[question.id] === position + 1}
                    onChange={() => void save(position + 1)} />
                  {choice}
                </label>
              ))}
            </fieldset>
            {busy && <p role="status">Saving…</p>}
            <div className="flex flex-wrap gap-3">
              <button className={secondary} disabled={busy || index === 0}
                onClick={() => setIndex(index - 1)}>Previous</button>
              {index < assessment.questions.length - 1 ? (
                <button className={button} disabled={busy || !(question.id in assessment.answers)}
                  onClick={() => setIndex(index + 1)}>Next question</button>
              ) : (
                <button className={button} disabled={busy || Object.keys(assessment.answers).length !== assessment.questions.length}
                  onClick={() => void changeAssessment('submit')}>Submit and see results</button>
              )}
            </div>
          </>
        )}
      {assessment && <footer className="space-y-1 border-t border-slate-200 pt-4 text-sm text-slate-700">
        <p>Instrument version {assessment.version}{assessment.scoring_version && ` · Scoring ${assessment.scoring_version}`}</p>
        <p>{assessment.attribution}</p>
        <p><a className="underline" href={assessment.source_url}>Item source</a>
          {' · '}<a className="underline" href={assessment.license_url}>Source licensing</a></p>
      </footer>}
    </section>
  )
}
