import { useState } from 'react'
import type { FormEvent } from 'react'
import { callApi } from '../account/api'
import { button, field } from '../account/StudentProfile'
import { Loading, percent, problem, Scores, secondary, useApiData } from './shared'

type Mark = { subject: string; marks: string; maximum_marks: string }
type RecordRow = Mark & { id: string; normalized: number }
type Academics = { grade: number | null; board: string | null; records: RecordRow[] }
const blank: Mark = { subject: '', marks: '', maximum_marks: '' }

function Editor({ token, initial }: { token: string; initial: Academics }) {
  const [data, setData] = useState(initial)
  const [grade, setGrade] = useState(initial.grade ?? 9)
  const [board, setBoard] = useState(initial.board ?? '')
  const [mark, setMark] = useState<Mark>(blank)
  const [editing, setEditing] = useState<string>()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [failure, setFailure] = useState('')
  const values = data.records.map((record) => record.normalized)
  const highest = Math.max(...values)
  const lowest = Math.min(...values)

  async function save(action: () => Promise<void>) {
    setBusy(true)
    setMessage('')
    setFailure('')
    try {
      await action()
      setMessage('Changes saved.')
    } catch (error) {
      setFailure(problem(error))
    } finally {
      setBusy(false)
    }
  }

  function saveSettings(event: FormEvent) {
    event.preventDefault()
    void save(async () => {
      const { data: refreshed } = await callApi<Academics>(token, 'PATCH', '/academics', { grade, board })
      setData(refreshed)
      setBoard(refreshed.board ?? '')
    })
  }

  function saveMark(event: FormEvent) {
    event.preventDefault()
    void save(async () => {
      const { data: updated } = await callApi<RecordRow>(
        token, editing ? 'PATCH' : 'POST', editing ? `/academics/${editing}` : '/academics', mark,
      )
      setData({ ...data, records: editing ? data.records.map((row) => row.id === editing ? updated : row) : [...data.records, updated] })
      setMark(blank)
      setEditing(undefined)
    })
  }

  return <section className="space-y-6">
    <h2 className="text-2xl font-semibold">Academic performance</h2>
    <form onSubmit={saveSettings}>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
        <label>Class<select className={field} value={grade} onChange={(event) => setGrade(Number(event.target.value))}>
          {[9, 10, 11, 12].map((value) => <option key={value}>{value}</option>)}
        </select></label>
        <label>Educational board<input className={field} value={board} onChange={(event) => setBoard(event.target.value)}
          placeholder="CBSE, ICSE or State Board" required maxLength={80} /></label>
        <button className={button}>Save class and board</button>
      </fieldset>
    </form>
    {data.grade ? <form onSubmit={saveMark}>
      <fieldset disabled={busy} className="space-y-3">
        <legend className="text-lg font-semibold">{editing ? 'Edit subject' : 'Add subject'}</legend>
        <p>Use the marks or numeric grade points and the maximum shown on your record.</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <label>Subject<input className={field} required maxLength={80} value={mark.subject}
            onChange={(event) => setMark({ ...mark, subject: event.target.value })} /></label>
          <label>Marks or points earned<input className={field} type="number" step="0.01" min="0"
            max={mark.maximum_marks || '99999.99'} required value={mark.marks}
            onChange={(event) => setMark({ ...mark, marks: event.target.value })} /></label>
          <label>Maximum marks or points<input className={field} type="number" step="0.01" min="0.01"
            max="99999.99" required value={mark.maximum_marks}
            onChange={(event) => setMark({ ...mark, maximum_marks: event.target.value })} /></label>
        </div>
        <button className={button}>{editing ? 'Save subject' : 'Add subject'}</button>
        {editing && <button type="button" className={`ml-3 ${secondary}`} onClick={() => {
          setEditing(undefined); setMark(blank)
        }}>Cancel edit</button>}
      </fieldset>
    </form> : <p>Save your class and board to add subjects.</p>}
    {failure && <p role="alert">{failure}</p>}
    <p role="status">{message}</p>
    {data.records.length > 0 && <>
      <h3 className="text-lg font-semibold">Normalized subject performance</h3>
      <Scores values={Object.fromEntries(data.records.map((row) => [row.subject, row.normalized]))} />
      {highest > lowest && <div className="space-y-1">
        <p>Highest recorded percentage · {data.records.filter((row) => row.normalized === highest).map((row) => row.subject).join(', ')}</p>
        <p>Lower recorded percentage to review · {data.records.filter((row) => row.normalized === lowest).map((row) => row.subject).join(', ')}</p>
      </div>}
      <ul className="space-y-2">
        {data.records.map((row) => <li key={row.id} className="flex flex-wrap items-center gap-3 rounded border border-slate-200 p-3">
          <span className="mr-auto">{row.subject} · {row.marks}/{row.maximum_marks} · {percent(row.normalized)}</span>
          <button className={secondary} disabled={busy} aria-label={`Edit ${row.subject}`} onClick={() => {
            setEditing(row.id); setMark({ subject: row.subject, marks: row.marks, maximum_marks: row.maximum_marks })
          }}>Edit</button>
          <button className={secondary} disabled={busy} aria-label={`Delete ${row.subject}`} onClick={() => {
            void save(async () => {
              await callApi(token, 'DELETE', `/academics/${row.id}`)
              setData({ ...data, records: data.records.filter((record) => record.id !== row.id) })
              if (editing === row.id) { setEditing(undefined); setMark(blank) }
            })
          }}>Delete</button>
        </li>)}
      </ul>
    </>}
  </section>
}

export default function AcademicPage({ token }: { token: string }) {
  const { data, error, retry } = useApiData<Academics>(token, '/academics')
  return data ? <Editor initial={data} token={token} /> : <Loading error={error} retry={retry} />
}
