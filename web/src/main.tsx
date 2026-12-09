import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import './styles/tokens.css'
import App from './App.tsx'
import CatchUpRoute from './routes/CatchUpRoute.tsx'
import WallRoute from './routes/WallRoute.tsx'

// Routes: productContext.md -> Ekranlar. "/" becomes "Who are you?" in feature 15.
const router = createBrowserRouter([
  { path: '/', Component: App },
  { path: '/wall', Component: WallRoute },
  { path: '/catchup', Component: CatchUpRoute },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
