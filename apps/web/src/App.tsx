import axios from 'axios'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

const apiUrl = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')
const healthUrl = `${apiUrl}/api/v1/health`

type Status = 'checking' | 'ready' | 'degraded' | 'error'

const content: Record<Status, { title: string; detail: string }> = {
  checking: { title: 'Checking connection', detail: 'Contacting the CareerNova API.' },
  ready: { title: 'Connected', detail: 'The API is reachable and PostgreSQL with pgvector is ready.' },
  degraded: { title: 'Database unavailable', detail: 'The API responded, but its PostgreSQL or pgvector check failed.' },
  error: { title: 'Could not verify connection', detail: 'Check that the API is running and the frontend origin is allowed.' },
}

async function checkHealth(signal: AbortSignal): Promise<Status> {
  const { status, data } = await axios.get(healthUrl, {
    signal,
    timeout: 12000,
    validateStatus: (code) => code === 200 || code === 503,
  })

  if (status === 200 && data?.status === 'ok' && data.database === 'ready') return 'ready'
  if (status === 503 && data?.status === 'degraded' && data.database === 'unavailable') return 'degraded'
  return 'error'
}

export default function App() {
  const [status, setStatus] = useState<Status>('checking')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    void checkHealth(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setStatus(result)
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('error')
      })
    return () => controller.abort()
  }, [attempt])

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-2xl items-center px-6 py-12">
      <section className="w-full overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
        <header className="bg-slate-950 px-7 py-9 text-white sm:px-10">
          <p className="mb-3 text-sm font-semibold tracking-wide text-teal-300">CareerNova</p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Connection status</h1>
        </header>
        <div className="px-7 py-8 sm:px-10">
          <div role="status" className="mb-6">
            <h2 className="text-lg font-semibold">{content[status].title}</h2>
            <p className="mt-1 text-slate-600">{content[status].detail}</p>
          </div>
          <p className="mb-6 break-all rounded-lg bg-slate-100 px-3 py-2 font-mono text-sm text-slate-700">{healthUrl}</p>
          <button
            type="button"
            className="rounded-lg bg-teal-800 px-4 py-2.5 font-semibold text-white hover:bg-teal-900 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-800 disabled:opacity-60"
            disabled={status === 'checking'}
            onClick={() => {
              setStatus('checking')
              setAttempt((value) => value + 1)
            }}
          >
            Check again
          </button>
          <Link className="ml-4 inline-block font-semibold text-teal-800 underline" to="/account">Account</Link>
        </div>
      </section>
    </main>
  )
}
