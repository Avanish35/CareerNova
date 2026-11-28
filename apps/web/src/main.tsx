import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import App from './App'
import './styles.css'

const AccountPage = lazy(() => import('./account/AccountPage'))

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Suspense fallback={<p className="p-6" role="status">Loading…</p>}>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="/account" element={<AccountPage />} />
          <Route path="/account/riasec" element={<AccountPage />} />
          <Route path="/account/recovery" element={<AccountPage />} />
          <Route path="*" element={<p className="p-6">Page not found. <a href="/">Return to CareerNova</a></p>} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
)
