import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { callApi, httpStatus } from '../account/api'
import { button } from '../account/StudentProfile'
import { link, Loading, percent, problem, useApiData } from '../phase4/shared'
import { careerPath, runsPath } from './api'
import type { ReportSummary, Run, RunSummary } from './api'

export function CareerMatches({ token }: { token: string }) {
  const { data, error, retry } = useApiData<RunSummary[]>(token, runsPath)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  const navigate = useNavigate()

  async function rank() {
    setBusy(true)
    setFailure('')
    try {
      const { data: run } = await callApi<Run>(token, 'POST', runsPath, {})
      navigate(`${careerPath}/${run.id}`)
    } catch (err) {
      setFailure(httpStatus(err) === 409
        ? 'Complete an assessment or save relevant subject marks before generating matches.'
        : problem(err))
    } finally {
      setBusy(false)
    }
  }

  return <section className="space-y-5">
    <h2 className="text-2xl font-semibold">Career matches</h2>
    <p>Explore paths based on your saved assessments and academic profile.</p>
    {!data ? <Loading error={error} retry={retry} /> : <>
      <button className={button} disabled={busy} onClick={() => void rank()}>
        {busy ? 'Finding matches…' : 'Generate career matches'}
      </button>
      {failure && <p role="alert">{failure}</p>}
      <h3 className="text-lg font-semibold">Saved matches</h3>
      {data.length ? <ul className="space-y-2">
        {data.map((run) => <li key={run.id}>
          <Link className={link} to={`${careerPath}/${run.id}`}>
            {new Date(run.created_at).toLocaleString()}
          </Link>
        </li>)}
      </ul> : <p>No saved matching runs yet.</p>}
    </>}
  </section>
}

export function CareerRun({ token }: { token: string }) {
  const { runId } = useParams()
  const { data: run, error, retry } = useApiData<Run>(token, `${runsPath}/${runId}`)
  const { data: reports, error: reportsError, retry: retryReports } = useApiData<ReportSummary[]>(
    token, `${runsPath}/${runId}/reports`,
  )
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()

  async function report() {
    setBusy(true)
    setFailure('')
    try {
      const { data } = await callApi<ReportSummary>(
        token, 'POST', `${runsPath}/${runId}/reports`, undefined, undefined, 120_000,
      )
      navigate(`${careerPath}/${runId}/reports/${data.id}`)
    } catch (err) {
      setFailure(httpStatus(err) === 503
        ? 'The explanation service is unavailable. Your matches and previous reports are still saved.'
        : problem(err))
    } finally {
      setBusy(false)
    }
  }

  if (!run) return <Loading error={error} retry={retry} />
  return <section className="space-y-5">
    <Link className={link} to={careerPath}>Back to career matches</Link>
    <h2 className="text-2xl font-semibold">Your ranked career matches</h2>
    {run.demonstration_catalogue && <p>Compatibility uses demonstration career targets.</p>}
    <ol className="space-y-3">
      {run.results.map((result) => <li key={result.career_id} className="space-y-2 rounded-xl border border-slate-200 p-4">
        <h3 className="font-semibold">{result.rank}. {result.title}</h3>
        <p>{result.description}</p>
        <p><strong>{percent(result.compatibility)}</strong> compatibility · <strong>{percent(result.coverage)}</strong> evidence coverage</p>
      </li>)}
    </ol>
    <button className={button} disabled={busy} onClick={() => void report()}>
      {busy ? 'Building your report…' : 'Generate career report'}
    </button>
    {busy && <p role="status">The report can take a minute when source documents are available.</p>}
    {failure && <p role="alert">{failure}</p>}
    <h3 className="text-lg font-semibold">Saved reports</h3>
    {!reports ? <Loading error={reportsError} retry={retryReports} /> : reports.length ? <ul className="space-y-2">
      {reports.map((item) => <li key={item.id}>
        <Link className={link} to={`${careerPath}/${runId}/reports/${item.id}`}>
          {new Date(item.created_at).toLocaleString()} · {item.prompt_version}
        </Link>
      </li>)}
    </ul> : <p>No reports for this run yet.</p>}
  </section>
}
