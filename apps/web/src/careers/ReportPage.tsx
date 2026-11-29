import { Link, useParams } from 'react-router-dom'
import { label, link, Loading, percent, useApiData } from '../phase4/shared'
import { careerPath, runsPath } from './api'
import type { CareerExplanation, Observation, Report } from './api'
import ReportActions from './ReportActions'

const topics: Record<string, string> = {
  career_overview: 'Career overview', skills: 'Skills', education: 'Education', next_step: 'Next steps',
  stream: 'Educational streams', degree: 'Degrees and programmes', entrance_exam: 'Entrance examinations',
}
const stages: Record<string, string> = { now: 'Now', this_term: 'This term', before_applying: 'Before applying' }
const status = {
  grounded: 'Cited evidence available', insufficient_evidence: 'Limited source evidence', review_required: 'Source selection needs review',
}

function Observations({ name, items }: { name: string; items: Observation[] }) {
  return <section className="space-y-1">
    <h4 className="font-semibold">{name}</h4>
    {items.length ? <ul className="list-disc space-y-1 pl-5">
      {items.map((item) => <li key={`${item.feature}-${item.demonstration_target}`}>
        {label(item.feature)} · {percent(item.student_value)} in your profile · {percent(item.demonstration_target)} example target
      </li>)}
    </ul> : <p>No examples identified from the available profile data.</p>}
  </section>
}

function CareerSection({ career }: { career: CareerExplanation }) {
  const anchor = (citation: string) => `evidence-${career.rank}-${citation}`
  return <article className="space-y-5 rounded-2xl border border-slate-200 p-5 sm:p-7">
    <header className="space-y-1">
      <h3 className="text-xl font-semibold">{career.rank}. {career.title}</h3>
      <p>{percent(career.compatibility)} compatibility · {percent(career.coverage)} evidence coverage</p>
      <p className="font-semibold text-teal-800">{status[career.status]}</p>
      {career.school_class && <p>Planning for Class {career.school_class}</p>}
    </header>
    <section className="space-y-2">
      <h4 className="font-semibold">Why this matched</h4>
      {career.suitability && <p>{career.suitability}</p>}
      <ul className="list-disc pl-5">
        {career.match_factors.map((factor) => <li key={factor.dimension}>
          {label(factor.dimension)} contributed {percent(factor.contribution).replace('%', '')} percentage points
        </li>)}
      </ul>
    </section>
    <div className="grid gap-4 sm:grid-cols-2">
      <Observations name="Strengths in this example match" items={career.strengths} />
      <Observations name="Skills and subjects to practise" items={career.skill_gaps} />
    </div>
    {career.roadmap.length > 0 && <section className="space-y-2">
      <h4 className="font-semibold">Your learning roadmap</h4>
      <ol className="space-y-2 border-l-2 border-teal-200 pl-4">
        {career.roadmap.map((step) => <li key={step.stage}>
          <strong>{stages[step.stage]}</strong>
          <p>{step.description} {step.citation_id && <a className={link} href={`#${anchor(step.citation_id)}`}>[{step.citation_id}]</a>}</p>
        </li>)}
      </ol>
    </section>}
    {career.citations.length > 0 && <section className="space-y-2">
      <h4 className="font-semibold">Sources</h4>
      <div className="space-y-3">
        {career.citations.map(({ citation_id, topic, evidence }) => <details key={citation_id} className="rounded-lg bg-slate-50 p-3">
          <summary id={anchor(citation_id)} className="cursor-pointer font-medium">[{citation_id}] {topics[topic]} · {evidence.title}</summary>
          <blockquote className="my-2 border-l-2 border-slate-300 pl-3 whitespace-pre-wrap">{evidence.text}</blockquote>
          <p>{evidence.publisher} · Reviewed {evidence.verified_on} · <a className={link} href={evidence.source_url} target="_blank" rel="noreferrer">Open source</a></p>
        </details>)}
      </div>
    </section>}
    {career.uncertainties.length > 0 && <section className="space-y-2">
      <h4 className="font-semibold">What still needs checking</h4>
      <ul className="list-disc pl-5">
        {career.uncertainties.map((message) => <li key={message}>{message}</li>)}
      </ul>
    </section>}
  </article>
}

export function ReportPage({ token }: { token: string }) {
  const { runId, reportId } = useParams()
  const endpoint = `${runsPath}/${runId}/reports/${reportId}`
  const { data, error, retry } = useApiData<Report>(token, endpoint)
  if (!data) return <Loading error={error} retry={retry} />
  return <section className="space-y-5">
    <Link className={link} to={`${careerPath}/${runId}`}>Back to ranked matches</Link>
    <h2 className="text-2xl font-semibold">Career exploration report</h2>
    <p>Use this report to explore options and discuss them with a teacher or counsellor. Confirm current admissions information with the institution or exam authority.</p>
    {data.careers.map((career) => <CareerSection key={career.career_id} career={career} />)}
    <ReportActions token={token} endpoint={endpoint} reportId={data.id} />
    <p className="text-sm text-slate-700">Catalogue {data.catalogue_version} · Prompt {data.prompt_version}
      {data.explanation_model && ` · ${data.explanation_model}`}</p>
  </section>
}
