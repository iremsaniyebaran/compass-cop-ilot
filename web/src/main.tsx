import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { registerSW } from 'virtual:pwa-register'
import './styles/tokens.css'
import './styles/theme-elia.css'
import { applyTheme } from './api/theme.ts'
import CatchUpRoute from './routes/CatchUpRoute.tsx'
import ReportRoute from './routes/ReportRoute.tsx'
import RolePicker from './routes/RolePicker.tsx'
import ScorecardRoute from './routes/ScorecardRoute.tsx'
import { CellRoute, GuardedWall, OverviewRoute, PhoneRoute, SimpleRoute } from './routes/ViewRoutes.tsx'

// Routes: productContext.md -> Ekranlar. Without a role every view goes to "/" (except /catchup, /scorecard).
const router = createBrowserRouter([
  { path: '/', Component: RolePicker },
  { path: '/wall', Component: GuardedWall },
  { path: '/onizleme', Component: SimpleRoute },
  { path: '/overview', Component: OverviewRoute },
  { path: '/cell/:cellId', Component: CellRoute },
  { path: '/phone', Component: PhoneRoute },
  { path: '/catchup', Component: CatchUpRoute },
  { path: '/report', Component: ReportRoute },
  { path: '/scorecard', Component: ScorecardRoute },
])

applyTheme() // classic dark (default) or the Elia look, feature 22

registerSW({ immediate: true }) // installable app, shell available offline (feature 15)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
