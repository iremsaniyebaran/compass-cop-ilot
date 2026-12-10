// Role-guarded views on the API; ?mock=1 keeps the team-written mock (UI work without the API running).
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { apiSource } from '../api/client.ts'
import { mockSource } from '../api/mock.ts'
import { DataContext } from '../api/source.tsx'
import CellPage from './Cell.tsx'
import OverviewPage from './Overview.tsx'
import PhonePage from './Phone.tsx'
import RequireRole from './RequireRole.tsx'
import SimplePage from './Simple.tsx'
import WallRoute from './WallRoute.tsx'

function Source({ children }: { children: (mock: boolean) => ReactNode }) {
  const mock = useSearchParams()[0].get('mock') === '1'
  return <DataContext value={mock ? mockSource : apiSource}>{children(mock)}</DataContext>
}

export function GuardedWall() {
  return (
    <RequireRole>
      <WallRoute />
    </RequireRole>
  )
}

export function CellRoute() {
  return (
    <RequireRole>
      <Source>{(mock) => <CellPage mock={mock} />}</Source>
    </RequireRole>
  )
}

export function PhoneRoute() {
  return (
    <RequireRole>
      <Source>{(mock) => <PhonePage mock={mock} />}</Source>
    </RequireRole>
  )
}

/** /onizleme: the simple Wall (preview), same live data as the Wall. */
export function SimpleRoute() {
  return (
    <RequireRole>
      <Source>{() => <SimplePage />}</Source>
    </RequireRole>
  )
}

/** /overview: the light, Elia-coloured dashboard (feature 22, option D); the Wall stays at /wall. */
export function OverviewRoute() {
  return (
    <RequireRole>
      <Source>{() => <OverviewPage />}</Source>
    </RequireRole>
  )
}
