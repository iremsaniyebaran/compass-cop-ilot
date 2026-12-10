// /report reads the API (a cell or crisis management role is needed, like "I just walked in").
import { apiSource } from '../api/client.ts'
import { DataContext } from '../api/source.tsx'
import ReportPage from './Report.tsx'
import RequireRole from './RequireRole.tsx'

export default function ReportRoute() {
  return (
    <RequireRole>
      <DataContext value={apiSource}>
        <ReportPage />
      </DataContext>
    </RequireRole>
  )
}
