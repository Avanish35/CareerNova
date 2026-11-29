import { Link, Route, Routes } from 'react-router-dom'
import { CareerMatches, CareerRun } from '../careers/CareerPages'
import { ReportPage } from '../careers/ReportPage'
import StudentDashboard from '../dashboards/StudentDashboard'
import AcademicPage from './AcademicPage'
import { AssessmentAttempt, AssessmentCatalogue, AssessmentResults, AssessmentStart } from './AssessmentPages'
import { label, link, Loading, Scores, useApiData } from './shared'

type Features = {
  version: string; generated_at: string; missing: string[]
  features: Record<string, Record<string, number> | null>
  sources: Record<string, { version: string; scoring_version?: string; difficulty?: string }>
}

function FeatureDashboard({ token }: { token: string }) {
  const { data, error, retry } = useApiData<Features>(token, '/students/me/features')
  if (!data) return <Loading error={error} retry={retry} />
  return <section className="space-y-5">
    <h2 className="text-2xl font-semibold">Student feature profile</h2>
    <p>Assessment scores come from demonstration activities for practice and reflection.</p>
    <p>{data.missing.length ? `Still missing: ${data.missing.map(label).join(', ')}.` : 'All five dimensions have saved results.'}</p>
    <div className="grid gap-4 sm:grid-cols-2">
      {Object.entries(data.features).map(([kind, scores]) => <section key={kind} className="min-w-0 rounded-xl border border-slate-200 p-4">
        <h3 className="font-semibold">{label(kind)}</h3>
        {scores ? <>
          <Scores values={scores} />
          <p className="mt-2 text-sm text-slate-700">Source {data.sources[kind]?.version}
            {data.sources[kind]?.scoring_version && ` · ${data.sources[kind].scoring_version}`}</p>
        </> : <p className="mt-2 text-slate-700">No saved scores yet.</p>}
      </section>)}
    </div>
    <p className="text-sm text-slate-700">Feature version {data.version} · Saved {new Date(data.generated_at).toLocaleString()}</p>
  </section>
}

export default function Phase4Pages({ token }: { token: string }) {
  return <>
    <nav aria-label="Student assessments" className="flex flex-wrap gap-4">
      <Link className={link} to="/account">Account</Link>
      <Link className={link} to="/account/dashboard">Dashboard</Link>
      <Link className={link} to="/account/assessments">Assessments</Link>
      <Link className={link} to="/account/academics">Academics</Link>
      <Link className={link} to="/account/features">Feature profile</Link>
      <Link className={link} to="/account/careers">Career matches</Link>
    </nav>
    <Routes>
      <Route path="assessments" element={<AssessmentCatalogue token={token} />} />
      <Route path="dashboard" element={<StudentDashboard token={token} />} />
      <Route path="assessments/definition/:id" element={<AssessmentStart token={token} />} />
      <Route path="assessments/attempt/:id" element={<AssessmentAttempt token={token} />} />
      <Route path="assessments/attempt/:id/results" element={<AssessmentResults token={token} />} />
      <Route path="academics" element={<AcademicPage token={token} />} />
      <Route path="features" element={<FeatureDashboard token={token} />} />
      <Route path="careers" element={<CareerMatches token={token} />} />
      <Route path="careers/:runId" element={<CareerRun token={token} />} />
      <Route path="careers/:runId/reports/:reportId" element={<ReportPage token={token} />} />
      <Route path="*" element={<p>Page not found.</p>} />
    </Routes>
  </>
}
