// @vitest-environment jsdom
import { AxiosHeaders } from 'axios'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { callApi, httpStatus } from '../account/api'
import CounsellorDashboard from './CounsellorDashboard'
import StudentDashboard from './StudentDashboard'

vi.mock('../account/api', () => ({ callApi: vi.fn(), httpStatus: vi.fn() }))
const api = vi.mocked(callApi)

function reply(data: unknown) {
  return { data, status: 200, statusText: 'OK', headers: {}, config: { headers: new AxiosHeaders() } }
}

afterEach(() => { cleanup(); vi.resetAllMocks() })

test('a permissions-blocked student sees a direct link to profile permissions', async () => {
  vi.mocked(httpStatus).mockReturnValue(403)
  api.mockImplementation(async (_token, _method, path) => {
    if (path.endsWith('/dashboard')) throw new Error('Permissions required')
    return reply([])
  })
  render(<MemoryRouter><StudentDashboard token="student" /></MemoryRouter>)
  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Open profile and permissions' }).getAttribute('href')).toBe('/account/profile')
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})

test('student dashboard shows saved progress and updates per-counsellor sharing', async () => {
  api.mockImplementation(async (_token, method, path) => {
    if (path.endsWith('/dashboard')) return reply({
      completion: { riasec: false, academics: true },
      features: { features: { riasec: null } }, latest_run: null, recommendations: [], reports: [],
    })
    return reply(method === 'GET' ? [{
      counsellor_id: 'test-counsellor', guardian_approved: true, student_agreed: false,
    }] : {})
  })
  render(<MemoryRouter><StudentDashboard token="student" /></MemoryRouter>)
  expect(await screen.findByText('1 of 5 profile dimensions complete')).toBeTruthy()
  const sharing = await screen.findByRole('checkbox', { name: 'Share my feature profile with this counsellor' })
  fireEvent.click(sharing)
  expect(api).toHaveBeenCalledWith('student', 'PUT', '/students/me/counsellors/test-counsellor', { agreed: true })
})

test('counsellor opens an assigned student and saves a separate evaluation', async () => {
  api.mockImplementation(async (_token, method, path, body) => {
    if (method === 'PUT') return reply(body)
    if (path === '/counsellor/students') return reply(['assigned-student'])
    return reply({ features: { features: { riasec: null }, missing: ['riasec'] },
      careers: [{ id: 'career-1', title: 'Design', catalogue_version: 'demo' }], evaluations: [] })
  })
  render(<CounsellorDashboard token="counsellor" />)
  fireEvent.change(await screen.findByLabelText('Authorized student'), { target: { value: 'assigned-student' } })
  fireEvent.change(await screen.findByLabelText('Career'), { target: { value: 'career-1' } })
  fireEvent.change(screen.getByLabelText('Evaluation and feedback'), { target: { value: 'Explore hands-on practice.' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save evaluation' }))
  expect(await screen.findByText('Evaluation saved.')).toBeTruthy()
  expect(api).toHaveBeenCalledWith('counsellor', 'PUT', '/counsellor/students/assigned-student/evaluation',
    { career_id: 'career-1', rating: 3, rationale: 'Explore hands-on practice.' })
})
