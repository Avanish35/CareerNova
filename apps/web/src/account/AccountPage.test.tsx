// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, expect, test, vi } from 'vitest'
import AccountPage from './AccountPage'

const state = vi.hoisted(() => ({ role: 'student', signedIn: true }))

vi.mock('./supabase', () => ({
  supabase: {
    auth: {
      onAuthStateChange: (callback: (event: string, session: unknown) => void) => {
        callback('INITIAL_SESSION', state.signedIn ? { user: { id: 'test-user' }, access_token: 'test-token' } : null)
        return { data: { subscription: { unsubscribe() {} } } }
      },
    },
  },
}))

vi.mock('./api', () => ({
  callApi: async () => ({ data: { role: state.role, id: 'test-user' } }),
}))
vi.mock('../phase4/Phase4Pages', () => ({
  default: function StudentTools() { return <p>{useLocation().pathname}</p> },
}))
vi.mock('../dashboards/AdminDashboard', () => ({ default: () => <p>Administrator tools</p> }))

afterEach(() => {
  cleanup()
  state.role = 'student'
  state.signedIn = true
})

function open(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><AccountPage /></MemoryRouter>)
}

test('opens the dashboard for a signed-in student arriving at the account entry', async () => {
  open('/account')
  expect(await screen.findByText('/account/dashboard')).toBeTruthy()
})

test('keeps the requested student page after authentication', async () => {
  open('/account/careers')
  expect(await screen.findByText('/account/careers')).toBeTruthy()
})

test('keeps the administrator dashboard at the account entry', async () => {
  state.role = 'administrator'
  open('/account')
  expect(await screen.findByText('Administrator tools')).toBeTruthy()
})

test('opens registration from the homepage entry link', async () => {
  state.signedIn = false
  open('/account?mode=register')
  const password = await screen.findByLabelText('Password')
  expect(password.getAttribute('autocomplete')).toBe('new-password')
})
