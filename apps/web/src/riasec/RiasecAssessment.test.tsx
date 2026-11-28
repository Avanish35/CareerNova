// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AxiosHeaders } from 'axios'
import type { AxiosResponse } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import RiasecAssessment from './RiasecAssessment'
import { callApi } from '../account/api'

vi.mock('../account/api', () => ({ callApi: vi.fn(), httpStatus: () => undefined }))
const mockApi = vi.mocked(callApi)

function response<T>(data: T): AxiosResponse<T> {
  return { data, status: 200, statusText: 'OK', headers: {}, config: { headers: new AxiosHeaders() } }
}

afterEach(() => {
  cleanup()
  mockApi.mockReset()
})

const assessment = {
  title: 'RIASEC interest explorer',
  version: 'test-version',
  demonstration: true,
  attribution: 'Test bank',
  source_url: 'https://example.com',
  license_url: 'https://example.com',
  questions: [
    { id: 'first', prompt: 'First activity', demonstration: true },
    { id: 'second', prompt: 'Second activity', demonstration: true },
  ],
  attempt_id: 'draft',
  answers: { first: 2 },
  scores: null,
  scoring_version: null,
}

test('resumes the draft, saves the next rating and renders all six scores', async () => {
  const scores = Object.fromEntries('RIASEC'.split('').map((code) => [code, { raw: 4, count: 1, normalized: 75 }]))
  mockApi.mockResolvedValueOnce(response(assessment))
    .mockResolvedValueOnce(response({ rating: 4 }))
    .mockResolvedValueOnce(response({ ...assessment, answers: { first: 2, second: 4 }, scores,
      scoring_version: 'riasec-linear-v1' }))
  render(<MemoryRouter><RiasecAssessment token="test-token" /></MemoryRouter>)

  expect(await screen.findByText('Second activity')).toBeTruthy()
  expect(screen.getByText('1 of 2 answers saved')).toBeTruthy()
  expect(screen.getByText(/Demonstration assessment/)).toBeTruthy()
  fireEvent.click(screen.getByRole('radio', { name: 'Like' }))
  await screen.findByText('2 of 2 answers saved')
  expect(mockApi).toHaveBeenCalledWith('test-token', 'PUT', '/riasec/attempts/draft/answers/second', { rating: 4 })

  fireEvent.click(screen.getByRole('button', { name: 'Submit and see results' }))
  expect(await screen.findByRole('heading', { name: 'Your interest profile' })).toBeTruthy()
  expect(screen.getAllByRole('meter')).toHaveLength(6)
  expect(screen.getByRole('meter', { name: 'Investigative' }).getAttribute('value')).toBe('75')
})

test('keeps a failed answer unconfirmed and allows a retry', async () => {
  mockApi.mockResolvedValueOnce(response(assessment))
    .mockRejectedValueOnce(new Error('Offline'))
    .mockResolvedValueOnce(response({ rating: 4 }))
  render(<MemoryRouter><RiasecAssessment token="test-token" /></MemoryRouter>)

  const choice = await screen.findByRole('radio', { name: 'Like' })
  fireEvent.click(choice)
  expect(await screen.findByRole('alert')).toBeTruthy()
  expect((choice as HTMLInputElement).checked).toBe(false)
  expect(screen.getByText('1 of 2 answers saved')).toBeTruthy()
  fireEvent.click(choice)
  await waitFor(() => expect((choice as HTMLInputElement).checked).toBe(true))
})
