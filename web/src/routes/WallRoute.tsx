// /wall reads the API; /wall?mock=1 keeps the team-written mock (UI work without the API running).
import { useSearchParams } from 'react-router'
import { apiSource } from '../api/client.ts'
import { mockSource } from '../api/mock.ts'
import { DataContext } from '../api/source.tsx'
import Wall from './Wall.tsx'

export default function WallRoute() {
  const [params] = useSearchParams()
  const mock = params.get('mock') === '1'
  return (
    <DataContext value={mock ? mockSource : apiSource}>
      <Wall mock={mock} />
    </DataContext>
  )
}
