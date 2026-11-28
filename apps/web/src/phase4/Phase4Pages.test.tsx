// @vitest-environment jsdom
import { AxiosHeaders } from 'axios'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import { callApi, httpStatus } from '../account/api'
import Phase4Pages from './Phase4Pages'

vi.mock('../account/api', () => ({ callApi: vi.fn(), httpStatus: vi.fn() }))
const api = vi.mocked(callApi)

function reply(data: unknown) {
  return { data, status: 200, statusText: 'OK', headers: {}, config: { headers: new AxiosHeaders() } }
}

function open(path: string) {
  return render(<MemoryRouter initialEntries={[path]}>
    <Routes><Route path="/account/*" element={<Phase4Pages token="student-token" />} /></Routes>
  </MemoryRouter>)
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

test('resumes after saved answers, persists the next response, and opens the results route', async () => {
  const attempt = {
    id: 'draft', deadline_at: null, completed_at: null, answers: { q1: 2 },
    definition: { title: 'Personality preferences', questions: [
      { id: 'q1', prompt: 'First question', options: ['Disagree', 'Agree'] },
      { id: 'q2', prompt: 'Second question', options: ['Disagree', 'Agree'] },
    ] },
  }
  api.mockResolvedValueOnce(reply(attempt))
    .mockResolvedValueOnce(reply({ ...attempt, answers: { q1: 2, q2: 2 } }))
    .mockResolvedValueOnce(reply({}))
    .mockResolvedValueOnce(reply({
      ...attempt, scoring_version: 'assessment-v1', scores: {},
      definition: { ...attempt.definition, kind: 'personality', version: 'demo-1' },
    }))
  open('/account/assessments/attempt/draft')
  expect(await screen.findByText('Second question')).toBeTruthy()
  expect(screen.getByText('1 of 2 answers saved')).toBeTruthy()
  fireEvent.click(screen.getByRole('radio', { name: 'Agree' }))
  await screen.findByText('2 of 2 answers saved')
  expect(api).toHaveBeenCalledWith('student-token', 'PATCH', '/attempts/draft/answers', { answers: { q2: 2 } })
  fireEvent.click(screen.getByRole('button', { name: 'Submit and see results' }))
  expect(await screen.findByRole('heading', { name: 'Personality preferences results' })).toBeTruthy()
  expect(api).toHaveBeenCalledWith('student-token', 'POST', '/attempts/draft/submit')
  expect(api).toHaveBeenCalledWith('student-token', 'GET', '/attempts/draft/results', undefined, expect.any(AbortSignal))
})

test('shows consent guidance when the student cannot view academics', async () => {
  api.mockRejectedValueOnce(new Error('Forbidden'))
  vi.mocked(httpStatus).mockReturnValue(403)
  open('/account/academics')
  expect((await screen.findByRole('alert')).textContent).toMatch(/guardian authorisation/)
})
