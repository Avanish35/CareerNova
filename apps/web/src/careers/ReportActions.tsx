import { useState } from 'react'
import type { FormEvent } from 'react'
import { callApi, fetchPdf } from '../account/api'
import { button, field } from '../account/StudentProfile'
import { Loading, problem, secondary, useApiData } from '../phase4/shared'

type Feedback = { rating: number; feedback: string }

function FeedbackForm({ token, endpoint, initial }: { token: string; endpoint: string; initial: Feedback | null }) {
  const [rating, setRating] = useState(initial?.rating ?? 5)
  const [feedback, setFeedback] = useState(initial?.feedback ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(''); setSaved(false)
    try {
      const { data } = await callApi<Feedback>(token, 'PUT', endpoint, { rating, feedback })
      setFeedback(data.feedback); setSaved(true)
    } catch (err) { setError(problem(err)) }
    finally { setBusy(false) }
  }
  return <form onSubmit={submit} className="space-y-3 rounded-xl border border-slate-200 p-4">
    <h3 className="font-semibold">Report feedback</h3>
    <fieldset className="space-y-3" disabled={busy}>
      <label className="block">Usefulness rating<select className={field} value={rating} onChange={(e) => setRating(Number(e.target.value))}>
        {[1, 2, 3, 4, 5].map((value) => <option key={value}>{value}</option>)}
      </select></label>
      <label className="block">What worked or could improve?
        <textarea className={field} rows={3} maxLength={2000} required value={feedback} onChange={(e) => setFeedback(e.target.value)} />
      </label>
      <button className={button}>Save feedback</button>
    </fieldset>
    {saved && <p role="status">Feedback saved.</p>}
    {error && <p role="alert">{error}</p>}
  </form>
}

export default function ReportActions({ token, endpoint, reportId }: { token: string; endpoint: string; reportId: string }) {
  const feedbackPath = `${endpoint}/feedback`
  const { data, error, retry } = useApiData<Feedback | null>(token, feedbackPath)
  const [busy, setBusy] = useState(false)
  const [downloadError, setDownloadError] = useState('')
  async function download() {
    setBusy(true); setDownloadError('')
    try {
      const { data: pdf } = await fetchPdf(token, `${endpoint}/pdf`)
      const url = URL.createObjectURL(pdf)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `careernova-report-${reportId}.pdf`
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) { setDownloadError(problem(err)) }
    finally { setBusy(false) }
  }
  return <div className="space-y-4">
    <button className={secondary} disabled={busy} onClick={() => void download()}>{busy ? 'Preparing PDF…' : 'Download PDF'}</button>
    {downloadError && <p role="alert">{downloadError}</p>}
    {data === undefined ? <Loading error={error} retry={retry} />
      : <FeedbackForm key={feedbackPath} token={token} endpoint={feedbackPath} initial={data} />}
  </div>
}
