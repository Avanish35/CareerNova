// @vitest-environment jsdom
import { AxiosHeaders } from 'axios'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { callApi, httpStatus } from '../account/api'
import { CareerRun } from './CareerPages'
import { ReportPage } from './ReportPage'

vi.mock('../account/api', () => ({ callApi: vi.fn(), httpStatus: vi.fn() }))
const api = vi.mocked(callApi)

function reply(data: unknown) {
  return { data, status: 200, statusText: 'OK', headers: {}, config: { headers: new AxiosHeaders() } }
}

function open() {
  return render(<MemoryRouter initialEntries={['/account/careers/run-1']}>
    <Routes>
      <Route path="/account/careers/:runId" element={<CareerRun token="test-user" />} />
      <Route path="/account/careers/:runId/reports/:reportId" element={<ReportPage token="test-user" />} />
    </Routes>
  </MemoryRouter>)
}

const match = { career_id: 'visual-design', title: 'Visual design', description: 'Explore design',
  rank: 1, compatibility: 0.8, coverage: 0.4 }
const run = { id: 'run-1', results: [match], demonstration_catalogue: true }
const report = {
  id: 'report-1', prompt_version: 'test-v2', careers: [{
    ...match, status: 'grounded', school_class: 10, suitability: 'Academic performance contributed.',
    match_factors: [], strengths: [], skill_gaps: [], uncertainties: ['Entrance examination evidence is unavailable.'],
    roadmap: [{ stage: 'now', action: 'review_degree', description: 'Compare the options in the source.', citation_id: 'E1-1' }],
    citations: [{ citation_id: 'E1-1', topic: 'degree', evidence: {
      title: 'Course guide', publisher: 'Example institute', verified_on: '2025-01-01', source_url: 'https://example.org/guide',
      text: 'This catalogue describes a design degree.',
    } }],
  }],
}

afterEach(() => { cleanup(); vi.resetAllMocks() })

test('generates and displays a report with saved rank, roadmap, evidence, and uncertainty', async () => {
  api.mockImplementation(async (_token, method, path) => {
    if (method === 'POST') return reply(report)
    if (path.endsWith('/feedback')) return reply(null)
    if (path.endsWith('/reports')) return reply([])
    if (path.endsWith('/report-1')) return reply(report)
    return reply(run)
  })
  open()
  expect(await screen.findByText('1. Visual design')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Generate career report' }))
  expect(await screen.findByRole('heading', { name: 'Career exploration report' })).toBeTruthy()
  expect(screen.getByText('1. Visual design')).toBeTruthy()
  expect(screen.getByText('Your learning roadmap')).toBeTruthy()
  expect(screen.getByText('Planning for Class 10')).toBeTruthy()
  expect(screen.getByText('[E1-1] Degrees and programmes · Course guide')).toBeTruthy()
  expect(screen.getByText('Entrance examination evidence is unavailable.')).toBeTruthy()
  expect(api).toHaveBeenCalledWith('test-user', 'POST', '/recommendations/runs/run-1/reports', undefined, undefined, 120000)
})

test('keeps saved rankings available after a provider outage', async () => {
  api.mockImplementation(async (_token, method, path) => {
    if (method === 'POST') throw new Error('Provider unavailable')
    return reply(path.endsWith('/reports') ? [] : run)
  })
  vi.mocked(httpStatus).mockReturnValue(503)
  open()
  fireEvent.click(await screen.findByRole('button', { name: 'Generate career report' }))
  expect((await screen.findByRole('alert')).textContent).toMatch(/still saved/)
  expect(screen.getByText('1. Visual design')).toBeTruthy()
})
