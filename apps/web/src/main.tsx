import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import LandingPage from './LandingPage'
import './styles.css'

const AccountPage = lazy(() => import('./account/AccountPage'))
const ConnectionStatus = lazy(() => import('./App'))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Suspense fallback={<p className="p-6" role="status">Loading…</p>}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/status" element={<ConnectionStatus />} />
          <Route path="/account/*" element={<AccountPage />} />
          <Route path="*" element={<p className="p-6">Page not found. <a href="/">Return to CareerNova</a></p>} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
)
