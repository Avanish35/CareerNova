import { useState } from 'react'
import type { FormEvent } from 'react'
import { callApi } from '../account/api'
import { button, field } from '../account/StudentProfile'
import { Loading, problem, secondary, useApiData } from '../phase4/shared'

type View = 'catalogue' | 'assessment-definitions' | 'riasec-definition' | 'documents' | 'permissions'
type DocumentRow = { id: string; title: string; revision: number; withdrawn_at: string | null; source_url: string }

function useAdminAction() {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [failure, setFailure] = useState('')
  async function save(action: () => Promise<unknown>, success: string) {
    setBusy(true); setMessage(''); setFailure('')
    try { await action(); setMessage(success) }
    catch (error) { setFailure(error instanceof SyntaxError ? 'Enter valid JSON before publishing.' : problem(error)) }
    finally { setBusy(false) }
  }
  return { busy, save, notices: <>{failure && <p role="alert">{failure}</p>}{message && <p role="status">{message}</p>}</> }
}

function VersionEditor({ token, view }: { token: string; view: View }) {
  const path = `/admin/${view}`
  const { data, error, retry } = useApiData<unknown>(token, path)
  const [draft, setDraft] = useState('')
  const { save, busy, notices } = useAdminAction()
  if (!data) return <Loading error={error} retry={retry} />
  const definitions = Array.isArray(data) ? data : [data]
  return <form className="space-y-3" onSubmit={(event) => {
    event.preventDefault()
    void save(async () => { await callApi(token, 'POST', path, JSON.parse(draft)); retry() }, 'New version published.')
  }}>
    <p>Load a version as a template and give your edits a new version name.</p>
    <div className="flex flex-wrap gap-2">
      {definitions.map((row: { version: string }) => <button key={row.version} type="button" className={secondary}
        onClick={() => setDraft(JSON.stringify(row, null, 2))}>Load {row.version}</button>)}
    </div>
    <label className="block">Version definition (JSON)
      <textarea className={`${field} font-mono text-sm`} rows={15} spellCheck={false} required value={draft}
        onChange={(event) => setDraft(event.target.value)} /></label>
    <button className={button} disabled={busy || !draft}>Publish new version</button>
    {notices}
  </form>
}

function Documents({ token }: { token: string }) {
  const { data: careers, error: careersError, retry: retryCareers } = useApiData<{ id: string; title: string }[]>(token, '/admin/rag/careers')
  const { data, error, retry } = useApiData<DocumentRow[]>(token, '/admin/rag/documents')
  const { busy, save, notices } = useAdminAction()
  function ingest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    void save(async () => {
      await callApi(token, 'POST', '/admin/rag/documents', {
        ...values, revision: Number(values.revision), published_on: values.published_on || null,
      }, undefined, 120_000)
      retry()
    }, 'Document saved and indexed.')
  }
  return <div className="space-y-4">
    {!careers ? <Loading error={careersError} retry={retryCareers} /> : <form onSubmit={ingest}>
      <fieldset className="space-y-3" disabled={busy}>
        <legend className="font-semibold">Ingest curated evidence</legend>
        <label className="block">Career<select className={field} name="career_profile_id" required>
          {careers.map((career) => <option value={career.id} key={career.id}>{career.title}</option>)}
        </select></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>Title<input className={field} name="title" required maxLength={160} /></label>
          <label>Publisher<input className={field} name="publisher" required maxLength={160} /></label>
          <label>Public HTTPS URL<input className={field} name="source_url" type="url" required /></label>
          <label>Revision<input className={field} name="revision" type="number" min="1" defaultValue="1" required /></label>
          <label>Publication date<input className={field} name="published_on" type="date" /></label>
          <label>Verification date<input className={field} name="verified_on" type="date" required /></label>
        </div>
        <label className="block">Reviewed source text<textarea className={field} name="text" rows={6} required maxLength={100000} /></label>
        <button className={button}>{busy ? 'Saving…' : 'Ingest document'}</button>
      </fieldset>
    </form>}
    {notices}
    <h3 className="font-semibold">Document revisions</h3>
    {!data ? <Loading error={error} retry={retry} /> : data.length ? <ul className="space-y-2">
      {data.map((row) => <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-50 p-3">
        <a className="underline" href={row.source_url} target="_blank" rel="noreferrer">{row.title} · revision {row.revision}</a>
        {row.withdrawn_at ? <span>Withdrawn</span> : <button className={secondary} disabled={busy}
          onClick={() => void save(async () => {
            await callApi(token, 'POST', `/admin/rag/documents/${row.id}/withdraw`); retry()
          }, 'Revision withdrawn from future retrieval.')}>Withdraw revision</button>}
      </li>)}
    </ul> : <p>No documents ingested.</p>}
  </div>
}

function Permissions({ token }: { token: string }) {
  const { busy, save, notices } = useAdminAction()
  function submit(event: FormEvent<HTMLFormElement>, sharing: boolean) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const student = encodeURIComponent(String(values.get('student')).trim())
    const approved = values.get('consent') === 'on'
    void save(() => sharing
      ? callApi(token, 'PUT', `/admin/counselling/${student}/${encodeURIComponent(String(values.get('counsellor')).trim())}`,
        { assigned: values.get('assigned') === 'on', guardian_approved: approved })
      : callApi(token, 'POST', `/admin/students/${student}/guardian-consent`, { granted: approved }),
    'Permission record saved.')
  }
  return <div className="space-y-4">
    <p>Record guardian approval only after it has been confirmed for the specific student and purpose.</p>
    {[false, true].map((sharing) => <form key={String(sharing)} onSubmit={(event) => submit(event, sharing)}>
      <fieldset className="space-y-3 rounded border border-slate-200 p-4" disabled={busy}>
        <legend className="font-semibold">{sharing ? 'Counsellor assignment' : 'Student profile permission'}</legend>
        <label className="block">Student account ID<input className={field} name="student" required /></label>
        {sharing && <>
          <label className="block">Counsellor account ID<input className={field} name="counsellor" required /></label>
          <label className="flex gap-2"><input type="checkbox" name="assigned" /> Assign this counsellor</label>
        </>}
        <label className="flex gap-2"><input type="checkbox" name="consent" />
          {sharing ? 'Guardian approved sharing with this counsellor' : 'Guardian approved student profile use'}
        </label>
        <button className={button}>{sharing ? 'Save assignment' : 'Save profile permission'}</button>
      </fieldset>
    </form>)}
    {notices}
  </div>
}

export default function AdminDashboard({ token }: { token: string }) {
  const [view, setView] = useState<View>('catalogue')
  const views: Record<View, string> = {
    catalogue: 'Careers', 'assessment-definitions': 'Assessment definitions', 'riasec-definition': 'RIASEC bank',
    documents: 'Knowledge documents', permissions: 'Permissions',
  }
  return <section className="space-y-5">
    <h2 className="text-2xl font-semibold">Administrator dashboard</h2>
    <nav aria-label="Administrator tools" className="flex flex-wrap gap-2">
      {(Object.keys(views) as View[]).map((id) => <button className={`${secondary} ${view === id ? 'bg-teal-50' : ''}`}
        aria-pressed={view === id} onClick={() => setView(id)} key={id}>{views[id]}</button>)}
    </nav>
    {view === 'documents' ? <Documents token={token} /> : view === 'permissions' ? <Permissions token={token} />
      : <VersionEditor key={view} view={view} token={token} />}
  </section>
}
