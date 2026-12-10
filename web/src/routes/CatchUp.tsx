// 'I just walked in' /catchup (feature 13, productContext.md -> I just walked in): the crisis on one page,
// every line with its sources, and a time slider ("What did we know at 16:30?").
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { hhmm, longDate } from '../api/format.ts'
import { readScenario, saveScenario } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { CatchUp, ScenarioInfo } from '../api/types.ts'
import CatchUpSection from '../components/CatchUpSection.tsx'
import MessagePanel from '../components/MessagePanel.tsx'
import '../styles/wall.css'
import '../styles/catchup.css'

const OFFSET = '+01:00' // winter scenarios (CET); databaseSchema.md -> Bilinen sınırlar

type Props = { mock?: boolean }

export default function CatchUpPage({ mock = false }: Props) {
  const source = useData()
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [scenario, setScenario] = useState(readScenario)
  const [chosenAt, setAt] = useState<string | null>(null)
  const [page, setPage] = useState<CatchUp | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [panel, setPanel] = useState<{ ids: string[]; title: string } | null>(null)

  const info = scenarios.find((s) => s.id === scenario)
  const range = useMemo(
    () => (info ? { start: `${info.date}T${info.start}:00${OFFSET}`, end: `${info.date}T${info.end}:00${OFFSET}` } : null),
    [info],
  )
  const at = chosenAt ?? range?.end ?? null

  useEffect(() => {
    source.scenarios().then(setScenarios, () => setError("Can't reach the COP-ilot server."))
  }, [source])

  useEffect(() => {
    if (!at) return
    let alive = true
    source.catchup(scenario, at).then(
      (c) => {
        if (!alive) return
        setPage(c)
        setError(null)
      },
      (e: unknown) => alive && setError(e instanceof Error ? e.message : "Can't reach the COP-ilot server."),
    )
    return () => {
      alive = false
    }
  }, [source, scenario, at])

  const s = range ? new Date(range.start).getTime() : 0
  const minutes = range ? Math.round((new Date(range.end).getTime() - s) / 60000) : 0
  const pos = range && at ? Math.round((new Date(at).getTime() - s) / 60000) : 0
  const open = (ids: string[], title: string) => setPanel({ ids, title })

  return (
    <div className="catchup">
      <header className="cu-top">
        <Link className="brand" to="/wall" title="Back to the Wall">
          COP-ilot
        </Link>
        <h1 className="cu-title">I just walked in</h1>
        <Link className="cu-link" to="/report">Management report →</Link>
        <select aria-label="Scenario" value={scenario} onChange={(e) => {
          saveScenario(e.target.value)
          setScenario(e.target.value)
          setAt(null)
          setPage(null)
        }}>
          {scenarios.map((x) => (
            <option key={x.id} value={x.id}>
              {x.id} {x.label}
            </option>
          ))}
        </select>
        <span className="cu-asof">
          As of <time className="clock" dateTime={page?.as_of}>{hhmm(page?.as_of ?? at)}</time>
          {info && <span className="dim"> · {longDate(info.date)}</span>}
        </span>
        {range && (
          <label className="cu-slider">
            <span className="dim">What did we know at {hhmm(at)}?</span>
            <input
              type="range"
              min={0}
              max={minutes}
              value={Math.min(Math.max(pos, 0), minutes)}
              aria-label="Time of the picture"
              aria-valuetext={hhmm(at)}
              onChange={(e) => setAt(new Date(s + Number(e.target.value) * 60000).toISOString())}
            />
          </label>
        )}
      </header>
      {mock && <p className="banner mock">Mock data – this page is not connected to the API yet.</p>}
      {error && <p className="banner" role="alert">{error}</p>}
      {!page ? (
        <p className="empty">Loading scenario…</p>
      ) : (
        <main className="cu-grid">
          <div className="cu-col">
            <CatchUpSection title="Situation now" lines={page.situation} onOpen={open} className="cu-situation" />
            <CatchUpSection title="Turning points and corrections" lines={page.turning_points} onOpen={open} />
            <CatchUpSection title="Decisions at risk" lines={page.decisions_at_risk} onOpen={open} />
          </div>
          <div className="cu-col">
            <CatchUpSection title="Still open" lines={page.still_open} onOpen={open} />
            <CatchUpSection title="Said outside" lines={page.said_outside} onOpen={open} />
          </div>
        </main>
      )}
      {panel && <MessagePanel ids={panel.ids} title={panel.title} onClose={() => setPanel(null)} />}
    </div>
  )
}
