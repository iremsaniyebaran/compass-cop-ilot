// Open an incident from the checkpoint library by hand ("pylon down at Bastogne", a blackout): messages may
// not say it in words the rules recognise, or no message may come at all (no network, no model).
import { useEffect, useState } from 'react'
import { useData } from '../api/source.tsx'
import type { CheckpointType, Role } from '../api/types.ts'

type Props = { scenario: string; role: Role; at: string; onDone: () => void; onError: (message: string) => void }

export default function OpenIncident({ scenario, role, at, onDone, onError }: Props) {
  const source = useData()
  const [types, setTypes] = useState<CheckpointType[]>([])
  const [type, setType] = useState('')
  const [place, setPlace] = useState('')

  useEffect(() => {
    source.checkpointTypes().then(setTypes, () => setTypes([]))
  }, [source])

  const open = () => {
    if (!type || !place.trim()) return
    source.incidentAction(scenario, 'open_incident', `${type}:${place.trim()}`, role, at).then(
      () => {
        setPlace('')
        onDone()
      },
      (e: Error) => onError(e.message),
    )
  }

  if (types.length === 0) return null
  return (
    <form className="open-incident" onSubmit={(e) => { e.preventDefault(); open() }}>
      <span className="open-incident-help">
        <strong>Open an incident</strong>
        <span className="dim"> · something happened that is not on the list yet (a pylon fell, a caller reports an
          outage). Pick the type, then write the line number, the station or the place. Its checklist appears and you
          can tick the steps.</span>
      </span>
      <select aria-label="Incident type" value={type} onChange={(e) => setType(e.target.value)}>
        <option value="">Type…</option>
        {types.map((t) => (
          <option key={t.incident_type} value={t.incident_type}>
            {t.label.replace(/\s*\([^)]*\)/g, '')}
          </option>
        ))}
      </select>
      <input aria-label="Asset or place" placeholder="e.g. 380.141, Bastogne 220 kV or Nevele pylon 23" value={place}
        onChange={(e) => setPlace(e.target.value)} />
      <button type="submit" className="btn small" disabled={!type || !place.trim()}>Open</button>
    </form>
  )
}
