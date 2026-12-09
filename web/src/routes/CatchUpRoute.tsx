// /catchup reads the API; /catchup?mock=1 keeps the team-written mock (UI work without the API running).
import { useSearchParams } from 'react-router'
import { apiSource } from '../api/client.ts'
import { mockSource } from '../api/mock.ts'
import { DataContext } from '../api/source.tsx'
import CatchUpPage from './CatchUp.tsx'

export default function CatchUpRoute() {
  const [params] = useSearchParams()
  const mock = params.get('mock') === '1'
  return (
    <DataContext value={mock ? mockSource : apiSource}>
      <CatchUpPage mock={mock} />
    </DataContext>
  )
}
