// A Snapshot for a scenario moment, with the offline fallback (feature 15): when the server can't be reached,
// the last picture this device saw is shown and `offlineAt` says from when.
import { useEffect, useState } from 'react'
import { lastSnapshot, rememberSnapshot } from './session.ts'
import { useData } from './source.tsx'
import type { Snapshot } from './types.ts'

export function useSnapshot(scenario: string, at: string | null, tick = 0, paused = false) {
  const source = useData()
  const [snap, setSnap] = useState<Snapshot | null>(null)
  const [offlineAt, setOfflineAt] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    if (!at || paused) return
    let alive = true
    source.snapshot(scenario, at).then(
      (s) => {
        if (!alive) return
        setSnap(s)
        setOfflineAt(null)
        setError(null)
        rememberSnapshot(s)
      },
      (e: unknown) => {
        if (!alive) return
        const last = lastSnapshot(scenario)
        if (last) {
          setSnap(last)
          setOfflineAt(last.at)
        } else setError(e instanceof Error ? e.message : "Can't reach the COP-ilot server.")
      },
    )
    return () => {
      alive = false
    }
  }, [source, scenario, at, tick, paused])
  return { snap, setSnap, offlineAt, error }
}
