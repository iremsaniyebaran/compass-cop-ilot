// Which data source the screens use, and a small cache for source messages (chips, panel).
import { createContext, useContext, useEffect, useState } from 'react'
import type { DataSource, Message } from './types.ts'

export const DataContext = createContext<DataSource | null>(null)

export function useData(): DataSource {
  const source = useContext(DataContext)
  if (!source) throw new Error('DataContext missing')
  return source
}

const cache = new Map<string, Promise<Message>>()

export function useMessage(id: string | null): Message | null | 'missing' {
  const source = useData()
  const [msg, setMsg] = useState<Message | null | 'missing'>(null)
  useEffect(() => {
    if (!id) return
    let alive = true
    if (!cache.has(id)) cache.set(id, source.message(id))
    cache.get(id)!.then(
      (m) => alive && setMsg(m),
      () => alive && setMsg('missing'),
    )
    return () => {
      alive = false
    }
  }, [id, source])
  return id ? msg : null
}
