import { useEffect, useEffectEvent, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { callApi, httpStatus } from '../account/api'

export const secondary = 'rounded-full border border-slate-400 px-4 py-2 font-semibold hover:bg-slate-100 disabled:opacity-50'
export const link = 'font-semibold text-teal-800 underline'
export const permissionsRequired = 'Student assent and guardian authorisation are required. Check your account permissions.'

export const labels: Record<string, string> = {
  riasec: 'RIASEC interests', personality: 'Personality preferences',
  aptitude: 'Cognitive aptitude', emotional_intelligence: 'Emotional skills',
  academics: 'Academic performance',
  R: 'Realistic', I: 'Investigative', A: 'Artistic', S: 'Social', E: 'Enterprising', C: 'Conventional',
}

export const label = (key: string) => labels[key] ?? key.replaceAll('_', ' ').replace(/^./, (c) => c.toUpperCase())
export const percent = (ratio: number) => `${Number((ratio * 100).toFixed(1))}%`

export function problem(error: unknown) {
  switch (httpStatus(error)) {
    case 401: return 'Your session expired. Sign in again.'
    case 403: return permissionsRequired
    case 404: return 'This item could not be found.'
    case 409: return 'This action conflicts with saved records or the attempt is closed. Reload and try again.'
    case 422: return 'Check the entered values and try again.'
    default: return 'CareerNova could not complete the request. Check your connection and try again.'
  }
}

export function useApiData<T>(token: string, endpoint: string) {
  const [result, setResult] = useState<{ endpoint: string; data?: T; error?: string }>()
  const [revision, setRevision] = useState(0)
  const fetchData = useEffectEvent((signal: AbortSignal) => callApi<T>(token, 'GET', endpoint, undefined, signal))
  useEffect(() => {
    const controller = new AbortController()
    void fetchData(controller.signal).then(({ data: result }) => {
      if (!controller.signal.aborted) setResult({ endpoint, data: result })
    }).catch((failure: unknown) => {
      if (!controller.signal.aborted) setResult({ endpoint, error: problem(failure) })
    })
    return () => controller.abort()
  }, [endpoint, revision])
  function retry() {
    setResult(undefined)
    setRevision((value) => value + 1)
  }
  const current = result?.endpoint === endpoint ? result : undefined
  return { data: current?.data, error: current?.error ?? '', retry }
}

export function Loading({ error, retry }: { error: string; retry: () => void }) {
  return error ? <div className="space-y-2"><p role="alert">{error}</p>
    <button className={secondary} onClick={retry}>Try again</button></div> : <p role="status">Loading…</p>
}

export function Scores({ values }: { values: Record<string, number> }) {
  const rows = Object.entries(values).map(([key, ratio]) => ({ name: label(key), score: Number((ratio * 100).toFixed(1)) }))
  return <div>
    <div aria-hidden="true" className="min-w-0">
      <ResponsiveContainer width="100%" height={Math.max(160, 36 * rows.length)} initialDimension={{ width: 480, height: 180 }}>
        <BarChart data={rows} layout="vertical">
          <XAxis type="number" domain={[0, 100]} />
          <YAxis type="category" dataKey="name" hide />
          <Tooltip formatter={(value) => `${value}%`} />
          <Bar dataKey="score" fill="#476344" radius={[0, 5, 5, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
    <ul className="grid gap-x-6 gap-y-1 sm:grid-cols-2">
      {rows.map(({ name, score }) => <li key={name} className="flex justify-between gap-3"><span>{name}</span><strong>{score}%</strong></li>)}
    </ul>
  </div>
}
