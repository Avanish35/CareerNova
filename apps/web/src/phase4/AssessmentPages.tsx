import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { callApi } from '../account/api'
import { button } from '../account/StudentProfile'
import { label, link, Loading, percent, problem, Scores, secondary, useApiData } from './shared'

type Definition = {
  id: string; kind: string; title: string; version: string; difficulty: string
  time_limit_seconds: number | null; question_count: number; attempt_id: string | null; completed: boolean
}
type Attempt = {
  id: string; definition: Definition & { questions: { id: string; prompt: string; options: string[] }[] }
  deadline_at: string | null; completed_at: string | null; answers: Record<string, number>
  scoring_version: string | null
  scores: Record<string, { raw: number; minimum: number; maximum: number; normalized: number }> | null
}
const base = '/account/assessments'
const bipolar: Record<string, [string, string]> = {
  extraversion: ['Introversion', 'Extraversion'], intuition: ['Sensing', 'Intuition'],
  thinking: ['Feeling', 'Thinking'], judging: ['Perceiving', 'Judging'],
}

export function AssessmentCatalogue({ token }: { token: string }) {
  const { data, error, retry } = useApiData<Definition[]>(token, '/assessments')
  return <section className="space-y-4">
    <h2 className="text-2xl font-semibold">Assessments</h2>
    <Link className={link} to="/account/riasec">RIASEC interest explorer</Link>
    {!data ? <Loading error={error} retry={retry} /> : <ul className="grid gap-4 sm:grid-cols-2">
      {data.map((item) => <li key={item.id} className="space-y-2 rounded-xl border border-slate-200 p-4">
        <h3 className="font-semibold">{item.title}{item.kind === 'aptitude' && ` · ${label(item.difficulty)}`}</h3>
        <p>{item.question_count} questions{item.time_limit_seconds && ` · ${item.time_limit_seconds / 60} minutes` || ''}</p>
        <Link className={link} to={item.attempt_id
          ? `${base}/attempt/${item.attempt_id}${item.completed ? '/results' : ''}`
          : `${base}/definition/${item.id}`}>
          {item.completed ? 'View results' : item.attempt_id ? 'Resume' : 'Open assessment'}
        </Link>
        {item.completed && <Link className={`ml-4 ${link}`} to={`${base}/definition/${item.id}`}>Start again</Link>}
      </li>)}
    </ul>}
  </section>
}

export function AssessmentStart({ token }: { token: string }) {
  const { id } = useParams()
  const navigate = useNavigate()
  const { data, error, retry } = useApiData<Definition>(token, `/assessments/${id}`)
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  async function start() {
    setBusy(true)
    setFailure('')
    try {
      const { data: attempt } = await callApi<Attempt>(token, 'POST', '/attempts', { assessment_id: id })
      navigate(`${base}/attempt/${attempt.id}`)
    } catch (err) {
      setFailure(problem(err))
      setBusy(false)
    }
  }
  if (!data) return <Loading error={error} retry={retry} />
  return <section className="space-y-4">
    <h2 className="text-2xl font-semibold">{data.title}</h2>
    <p>Demonstration questions for reflection and practice.</p>
    <p>{data.question_count} questions. {data.time_limit_seconds ? `You have ${data.time_limit_seconds / 60} minutes from the moment you start.` : 'You can pause and resume.'}</p>
    <button className={button} disabled={busy} onClick={() => void start()}>Start assessment</button>
    {failure && <p role="alert">{failure}</p>}
  </section>
}

function AttemptForm({ initial, token }: { initial: Attempt; token: string }) {
  const [attempt, setAttempt] = useState(initial)
  const [index, setIndex] = useState(() => {
    const missing = initial.definition.questions.findIndex((question) => !(question.id in initial.answers))
    return missing < 0 ? initial.definition.questions.length - 1 : missing
  })
  const [now, setNow] = useState(Date.now)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const navigate = useNavigate()
  const questions = attempt.definition.questions
  const question = questions[index]
  const saved = Object.keys(attempt.answers).length
  const seconds = attempt.deadline_at === null ? null
    : Math.max(0, Math.ceil((Date.parse(attempt.deadline_at) - now) / 1000))

  useEffect(() => {
    if (!attempt.deadline_at || seconds === 0) return
    const timer = window.setInterval(() => setNow(Date.now()), 500)
    return () => window.clearInterval(timer)
  }, [attempt.deadline_at, seconds === 0])

  async function change(rating?: number) {
    setBusy(true)
    setError('')
    try {
      const path = `/attempts/${attempt.id}`
      if (rating === undefined) {
        await callApi<Attempt>(token, 'POST', `${path}/submit`)
        navigate(`${base}/attempt/${attempt.id}/results`)
      } else {
        const { data } = await callApi<Attempt>(token, 'PATCH', `${path}/answers`, { answers: { [question.id]: rating } })
        setAttempt(data)
      }
    } catch (failure) {
      setError(problem(failure))
    } finally {
      setBusy(false)
    }
  }

  return <section className="space-y-4">
    <h2 className="text-2xl font-semibold">{attempt.definition.title}</h2>
    <p>Demonstration questions</p>
    {seconds !== null && <p>{seconds > 0
      ? `Time remaining ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
      : 'Time expired. Submit your saved answers. Unanswered questions count as incorrect.'}</p>}
    <p id="assessment-progress">{saved} of {questions.length} answers saved</p>
    <progress className="w-full accent-teal-700" value={saved} max={questions.length} aria-labelledby="assessment-progress" />
    <fieldset className="space-y-2" disabled={busy || seconds === 0}>
      <legend className="mb-3 font-semibold"><span className="block text-sm">Question {index + 1} of {questions.length}</span>{question.prompt}</legend>
      {question.options.map((option, offset) => <label key={option} className="flex items-center gap-3 rounded border border-slate-300 p-3">
        <input type="radio" name={question.id} checked={attempt.answers[question.id] === offset + 1}
          onChange={() => void change(offset + 1)} />{option}</label>)}
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">Saving…</p>}
    <div className="flex flex-wrap gap-3">
      <button className={secondary} disabled={busy || index === 0} onClick={() => setIndex(index - 1)}>Previous</button>
      {index + 1 < questions.length && seconds !== 0 && <button className={button}
        disabled={busy || !(question.id in attempt.answers)} onClick={() => setIndex(index + 1)}>Next question</button>}
      {(index + 1 === questions.length || seconds === 0) && <button className={button}
        disabled={busy || (saved !== questions.length && seconds !== 0)} onClick={() => void change()}>Submit and see results</button>}
    </div>
  </section>
}

export function AssessmentAttempt({ token }: { token: string }) {
  const { id } = useParams()
  const { data, error, retry } = useApiData<Attempt>(token, `/attempts/${id}`)
  if (!data) return <Loading error={error} retry={retry} />
  if (data.completed_at) return <Link className={link} to={`${base}/attempt/${id}/results`}>View saved results</Link>
  return <AttemptForm key={data.id} initial={data} token={token} />
}

export function AssessmentResults({ token }: { token: string }) {
  const { id } = useParams()
  const { data, error, retry } = useApiData<Attempt>(token, `/attempts/${id}/results`)
  if (!data) return <Loading error={error} retry={retry} />
  const scores = Object.entries(data.scores ?? {})
  return <section className="space-y-4">
    <h2 className="text-2xl font-semibold">{data.definition.title} results</h2>
    {data.definition.kind === 'personality'
      ? <p>These results describe preferences. They do not predict career suitability.</p>
      : <p>These demonstration results support practice and reflection. They have no standardized or clinical interpretation.</p>}
    <Scores values={Object.fromEntries(scores.map(([key, value]) => [key, value.normalized]))} />
    <ul className="space-y-2">
      {scores.map(([key, value]) => <li key={key}>
        {bipolar[key] ? `${bipolar[key][0]} to ${bipolar[key][1]} · ${percent(value.normalized)} toward ${bipolar[key][1]}`
          : `${label(key)} · ${value.raw} / ${value.maximum}`}
      </li>)}
    </ul>
    <p className="text-sm text-slate-700">Instrument {data.definition.version} · Scoring {data.scoring_version}</p>
  </section>
}
