import { useState } from 'react'
import type { FormEvent } from 'react'
import { callApi } from '../account/api'
import { button, field } from '../account/StudentProfile'
import { label, Loading, problem, Scores } from '../phase4/shared'
import { useApiData } from '../phase4/shared'

type Career = { id: string; title: string; catalogue_version: string }
type Evaluation = { career_id: string; rating: number; rationale: string }
type Review = { features: { features: Record<string, Record<string, number> | null>; missing: string[] }
  careers: Career[]; evaluations: Evaluation[] }

function StudentReview({ token, student }: { token: string; student: string }) {
  const path = `/counsellor/students/${student}`
  const { data, error, retry } = useApiData<Review>(token, path)
  const [careerId, setCareerId] = useState('')
  const [rating, setRating] = useState('3')
  const [rationale, setRationale] = useState('')
  const [saved, setSaved] = useState<Evaluation>()
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  if (!data) return <Loading error={error} retry={retry} />
  const evaluations = saved ? [saved, ...data.evaluations.filter((item) => item.career_id !== saved.career_id)] : data.evaluations

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true); setFailure('')
    try {
      const { data: result } = await callApi<Evaluation>(token, 'PUT', `${path}/evaluation`,
        { career_id: careerId, rating: Number(rating), rationale })
      setSaved(result)
      retry()
    } catch (err) { setFailure(problem(err)) }
    finally { setBusy(false) }
  }
  return <div className="grid gap-6 lg:grid-cols-2">
    <section className="space-y-3">
      <h3 className="font-semibold">Student feature profile</h3>
      {Object.entries(data.features.features).map(([key, values]) => <details key={key} className="rounded-lg bg-slate-50 p-3">
        <summary className="cursor-pointer">{label(key)} · {values ? 'Complete' : 'Missing'}</summary>
        {values && <Scores values={values} />}
      </details>)}
    </section>
    <form className="space-y-3" onSubmit={save}>
      <h3 className="font-semibold">Independent suitability evaluation</h3>
      <fieldset disabled={busy} className="space-y-3">
        <label className="block">Career<select className={field} required value={careerId} onChange={(e) => {
          const id = e.target.value; const previous = evaluations.find((item) => item.career_id === id)
          setCareerId(id); setRating(String(previous?.rating ?? 3)); setRationale(previous?.rationale ?? ''); setSaved(undefined)
        }}>
          <option value="">Choose a career</option>
          {data.careers.map((career) => <option key={career.id} value={career.id}>{career.title}</option>)}
        </select></label>
        <label className="block">Suitability rating<select value={rating} onChange={(e) => setRating(e.target.value)} className={field}>
          {[1, 2, 3, 4, 5].map((value) => <option key={value}>{value}</option>)}
        </select></label>
        <label className="block">Evaluation and feedback<textarea className={field} rows={5} required maxLength={2000}
          value={rationale} onChange={(e) => setRationale(e.target.value)} /></label>
        <button className={button}>Save evaluation</button>
      </fieldset>
      {saved && <p role="status">Evaluation saved.</p>}
      {failure && <p role="alert">{failure}</p>}
      <ul className="space-y-2">{evaluations.map((item) => <li key={item.career_id} className="rounded bg-slate-50 p-2">
        <strong>{data.careers.find((career) => career.id === item.career_id)?.title ?? 'Earlier catalogue career'}</strong> · {item.rating}/5
        <p className="break-words">{item.rationale}</p>
      </li>)}</ul>
    </form>
  </div>
}

export default function CounsellorDashboard({ token }: { token: string }) {
  const { data, error, retry } = useApiData<string[]>(token, '/counsellor/students')
  const [student, setStudent] = useState('')
  return <section className="space-y-5">
    <h2 className="text-2xl font-semibold">Counsellor dashboard</h2>
    {!data ? <Loading error={error} retry={retry} /> : data.length
      ? <label className="block">Authorized student<select className={field} value={student} onChange={(e) => setStudent(e.target.value)}>
        <option value="">Choose a student</option>
        {data.map((id) => <option key={id}>{id}</option>)}
      </select></label> : <p>No students have completed sharing permissions for your account.</p>}
    {data?.includes(student) && <StudentReview key={student} token={token} student={student} />}
  </section>
}
