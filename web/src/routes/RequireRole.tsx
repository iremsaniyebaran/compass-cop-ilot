// Every view needs a role first (productContext.md -> Ekranlar): the API reads only with a signed session
// (docs/security.md S1.2). ?mock=1 (team-written mock, no API) opens without one. The page asked for comes back
// after "Who are you?" (?next=, a path on this site only).
import type { ReactNode } from 'react'
import { Navigate, useLocation, useSearchParams } from 'react-router'
import { readRole } from '../api/session.ts'

export default function RequireRole({ children }: { children: ReactNode }) {
  const { pathname, search } = useLocation()
  const mock = useSearchParams()[0].get('mock') === '1'
  if (readRole() || mock) return children
  return <Navigate to={`/?${new URLSearchParams({ next: pathname + search })}`} replace />
}
