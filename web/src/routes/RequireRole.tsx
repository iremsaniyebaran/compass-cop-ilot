// Every view except /catchup and /scorecard needs a role first (productContext.md -> Ekranlar).
import type { ReactNode } from 'react'
import { Navigate } from 'react-router'
import { readRole } from '../api/session.ts'

export default function RequireRole({ children }: { children: ReactNode }) {
  return readRole() ? children : <Navigate to="/" replace />
}
