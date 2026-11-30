import { useState } from 'react'
import { Link } from 'react-router-dom'
import { callApi } from '../account/api'
import { button } from '../account/StudentProfile'
import { careerPath, runsPath } from '../careers/api'
import type { Report, Match } from '../careers/api'
import { label, link, Loading, percent, permissionsRequired, problem, Scores, useApiData } from '../phase4/shared'

type ReportLink = { id: string; run_id: string; created_at: string }
type Access = { counsellor_id: string; guardian_approved: boolean; student_agreed: boolean }
type Dashboard = {
  completion: Record<string, boolean>
  features: { features: Record<string, Record<string, number> | null> }
  latest_run: { id: string } | null
  recommendations: (Match & { dimensions: Record<string, { score: number | null; contribution: number | null }> })[]
  reports: ReportLink[]
}

function Sharing({ token }: { token: string }) {
  const { data, error, retry } = useApiData<Access[]>(token, '/students/me/counsellors')
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  async function update(row: Access) {
    setBusy(true)
    setFailure('')
    try {
      await callApi(token, 'PUT', `/students/me/counsellors/${row.counsellor_id}`, { agreed: !row.student_agreed })
      retry()
    } catch (err) {
      setFailure(problem(err))
    } finally {
      setBusy(false)
    }
  }
  return <section className="space-y-2 rounded-xl border border-slate-200 p-4">
    <h3 className="font-semibold">Counsellor sharing</h3>
    {!data ? <Loading error={error} retry={retry} /> : data.length
      ? <ul className="space-y-3">
        {data.map((row) => <li key={row.counsellor_id} className="space-y-1">
          <p className="break-all">Counsellor {row.counsellor_id}</p>
          <p>{row.guardian_approved ? 'Guardian sharing approval recorded' : 'Guardian sharing approval pending'}</p>
          <label className="flex items-center gap-2">
            <input type="checkbox" disabled={busy} checked={row.student_agreed} onChange={() => void update(row)} />
            Share my feature profile with this counsellor
          </label>
        </li>)}
      </ul> : <p>No counsellor assigned.</p>}
    {failure && <p role="alert">{failure}</p>}
  </section>
}

function LatestRoadmap({ token, item }: { token: string; item: ReportLink }) {
  const url = `${careerPath}/${item.run_id}/reports/${item.id}`
  const { data, error, retry } = useApiData<Report>(token, `${runsPath}/${item.run_id}/reports/${item.id}`)
  if (!data) return <Loading error={error} retry={retry} />
  const career = data.careers[0]
  if (!career) return <Link className={link} to={url}>Open report</Link>
  return <div className="space-y-3">
    <p>{career.title}</p>
    {career.skill_gaps.length > 0 && <p>Areas to practise · {career.skill_gaps.map(({ feature }) => label(feature)).join(', ')}</p>}
    {career.roadmap.length > 0 && <ol className="list-decimal space-y-2 pl-6">
      {career.roadmap.map((step) => <li key={step.stage}><strong>{label(step.stage)}</strong> · {step.description}</li>)}
    </ol>}
    <Link className={link} to={url}>Read the full report and sources</Link>
  </div>
}

const tiles: Record<string, { name: string; path: string }> = {
  riasec: { name: 'Career interests', path: '/account/riasec' },
  personality: { name: 'Personality', path: '/account/assessments' },
  aptitude: { name: 'Aptitude', path: '/account/assessments' },
  emotional_intelligence: { name: 'Emotional skills', path: '/account/assessments' },
  academics: { name: 'Academics', path: '/account/academics' },
}

export default function StudentDashboard({ token }: { token: string }) {
  const { data, error, retry } = useApiData<Dashboard>(token, '/students/me/dashboard')
  const [selected, setSelected] = useState('riasec')
  const count = data ? Object.values(data.completion).filter(Boolean).length : 0
  const scores = data?.features.features[selected]
  const needsPermissions = error === permissionsRequired
  return <section className="space-y-6">
    <header className="rounded-[1.75rem] bg-teal-950 px-6 py-8 text-white sm:px-9 sm:py-10">
      <h2 className="text-2xl font-semibold sm:text-3xl">Student dashboard</h2>
      {data && <div className="mt-4 max-w-sm space-y-2 text-teal-100">
        <p>{count} of 5 profile dimensions complete</p>
        <progress className="block h-2 w-full overflow-hidden rounded-full accent-[#e3ecb2]" value={count} max={5} aria-label="Profile completion" />
      </div>}
    </header>
    {needsPermissions ? (
      <section aria-labelledby="dashboard-permissions" className="space-y-3 rounded-2xl border border-[#c7cdbd] bg-[#e9ecdc] p-5 sm:p-6">
        <h3 id="dashboard-permissions" className="text-lg font-bold">Set up your profile permissions</h3>
        <p role="alert" className="max-w-prose">Give your assent in Profile and permissions. A programme administrator records your guardian’s authorisation.</p>
        <Link to="/account/profile" className="inline-block rounded-full bg-[#19362c] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#315643]">Open profile and permissions</Link>
      </section>
    ) : !data ? <Loading error={error} retry={retry} /> : <>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {Object.entries(tiles).map(([key, tile]) => <Link key={key} to={tile.path}
          className="rounded-xl border border-slate-200 p-4 hover:border-teal-600 focus-visible:outline-2">
          <strong>{tile.name}</strong>
          <span className="block text-sm text-slate-700">{data.completion[key] ? 'Complete' : 'Not complete'}</span>
        </Link>)}
      </div>
      <section className="space-y-3 rounded-xl border border-slate-200 p-4">
        <h3 className="font-semibold">Profile scores</h3>
        <label className="flex flex-wrap items-center gap-3">Dimension
          <select className="rounded border border-slate-400 p-2" value={selected} onChange={(e) => setSelected(e.target.value)}>
            {Object.entries(tiles).map(([key, tile]) => <option value={key} key={key}>{tile.name}</option>)}
          </select>
        </label>
        {scores ? <Scores values={scores} /> : <p>No saved scores for this dimension yet.</p>}
      </section>
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="space-y-3 rounded-xl border border-slate-200 p-4">
          <h3 className="font-semibold">Latest career matches</h3>
          {data.recommendations.length ? <ol className="space-y-3">
            {data.recommendations.map((item) => {
              const strongest = Object.entries(item.dimensions).filter(([, row]) => row.contribution !== null)
                .sort(([, a], [, b]) => (b.contribution ?? 0) - (a.contribution ?? 0))[0]
              return <li className="rounded-lg bg-slate-50 p-3" key={item.career_id}>
                <p><strong>{item.rank}. {item.title}</strong></p>
                <p>{percent(item.compatibility)} compatibility · {percent(item.coverage)} coverage</p>
                {strongest && <p>Highest contribution · {label(strongest[0])}</p>}
              </li>
            })}
          </ol> : <p>Generate matches when your profile has enough evidence.</p>}
          <Link className={link} to={data.latest_run ? `${careerPath}/${data.latest_run.id}` : careerPath}>Open career matches</Link>
        </section>
        <section className="space-y-3 rounded-xl border border-slate-200 p-4">
          <h3 className="font-semibold">Latest roadmap</h3>
          {data.reports.length ? <LatestRoadmap token={token} item={data.reports[0]} /> : <p>Generate a career report to see a roadmap.</p>}
          <h4 className="font-semibold">Recent reports</h4>
          {data.reports.length ? <ul className="space-y-2">
            {data.reports.map((report) => <li key={report.id}><Link className={link}
              to={`${careerPath}/${report.run_id}/reports/${report.id}`}>{new Date(report.created_at).toLocaleString()}</Link></li>)}
          </ul> : <p>No saved reports.</p>}
        </section>
      </div>
    </>}
    <Sharing token={token} />
    {!needsPermissions && <Link className={link} to="/account/profile">Manage profile and permissions</Link>}
  </section>
}
