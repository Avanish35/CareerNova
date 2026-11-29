import axios from 'axios'

const baseURL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')
const api = axios.create({ baseURL: `${baseURL}/api/v1`, timeout: 12000 })

export function callApi<T>(token: string, method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', url: string, data?: unknown, signal?: AbortSignal, timeout = 12000) {
  return api.request<T>({ method, url, data, signal, timeout, headers: { Authorization: `Bearer ${token}` } })
}

export function httpStatus(error: unknown) {
  return axios.isAxiosError(error) ? error.response?.status : undefined
}

export function fetchPdf(token: string, url: string) {
  return api.get<Blob>(url, { responseType: 'blob', headers: { Authorization: `Bearer ${token}` } })
}

export type Account = {
  id: string
  role: 'student' | 'counsellor' | 'administrator' | 'researcher'
}

export type Consent = {
  policy_version: string
  student_assent: boolean
  guardian_authorisation: boolean
  research_preference: boolean
}

export type Mark = { subject: string; marks: string; maximum_marks: string }
export type Profile = { grade: number; board: string; stream: string | null; interests: string[]; marks: Mark[] }
