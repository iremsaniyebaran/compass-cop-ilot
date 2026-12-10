// Management report /report (Elia's use case 3: "handover and management reports"). One page for crisis management,
// the board or a cabinet: the grid in numbers, customers, incidents with stage and expected end, decisions on wrong
// information, what was said outside, who is waiting, the next three actions. Every line opens its sources.
// Printable (the browser's "Save as PDF" gives the paper version).
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { hhmm, longDate } from '../api/format.ts'
import { readScenario, saveScenario } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { Report, ScenarioInfo } from '../api/types.ts'
import MessagePanel from '../components/MessagePanel.tsx'
import '../styles/wall.css'
import '../styles/catchup.css'
import '../styles/report.css'

const OFFSET = '+01:00' // winter scenarios (CET); databaseSchema.md -> Bilinen sınırlar
const TONE: Record<string, string> = { red: 'red', amber: 'amber', green: 'green', info: '' }

export default function ReportPage() {
  const source = useData()
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [scenario, setScenario] = useState(readScenario)
  const [chosenAt, setAt] = useState<string | null>(null)
  const [rep, setRep] = useState<Report | null>(null)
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
    if (!at || !source.report) return
    let alive = true
    source.report(scenario, at).then(
      (r) => {
        if (!alive) return
        setRep(r)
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

  return (
    <div className="catchup report">
      <header className="cu-top">
        <Link className="brand" to="/wall" title="Back to the Wall">
          COP-ilot
        </Link>
        <h1 className="cu-title">Management report</h1>
        <select aria-label="Scenario" value={scenario} onChange={(e) => {
          saveScenario(e.target.value)
          setScenario(e.target.value)
          setAt(null)
          setRep(null)
        }}>
          {scenarios.map((x) => (
            <option key={x.id} value={x.id}>
              {x.id} {x.label}
            </option>
          ))}
        </select>
        <span className="cu-asof">
          As of <time className="clock" dateTime={rep?.at}>{hhmm(rep?.at ?? at)}</time>
          {info && <span className="dim"> · {longDate(info.date)}</span>}
        </span>
        {range && (
          <label className="cu-slider no-print">
            <span className="dim">Report at {hhmm(at)}</span>
            <input
              type="range"
              min={0}
              max={minutes}
              value={Math.min(Math.max(pos, 0), minutes)}
              aria-label="Time of the report"
              aria-valuetext={hhmm(at)}
              onChange={(e) => setAt(new Date(s + Number(e.target.value) * 60000).toISOString())}
            />
          </label>
        )}
        <button type="button" className="btn small no-print" onClick={() => window.print()}>
          Print / PDF
        </button>
        <Link className="cu-link no-print" to="/catchup">I just walked in →</Link>
      </header>
      {error && <p className="banner" role="alert">{error}</p>}
      {!rep ? (
        <p className="empty">Loading report…</p>
      ) : (
        <>
          <p className="rep-headline">{rep.headline}</p>
          <main className="rep-grid">
            {rep.sections.map((sec) => (
              <section key={sec.key} className={`panel cu-section rep-section rep-${sec.key}`} aria-labelledby={`rep-${sec.key}`}>
                <h2 id={`rep-${sec.key}`} className="section-title">{sec.title}</h2>
                <p className="rep-summary">{sec.summary}</p>
                {sec.lines.length > 0 && (
                  <ul className="cu-lines">
                    {sec.lines.map((l, n) => (
                      <li key={n} className={`cu-line ${TONE[l.tone]}`}>
                        <span className="rep-text">{l.text}</span>
                        {l.detail && <span className="dim rep-detail">{l.detail}</span>}
                        {l.evidence_message_ids.length > 0 && (
                          <button type="button" className="chip no-print"
                            onClick={() => setPanel({ ids: l.evidence_message_ids, title: l.text })}>
                            {l.evidence_message_ids.length} source{l.evidence_message_ids.length > 1 ? 's' : ''}
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </main>
          <p className="dim rep-foot">
            Built by rules from the same picture as the Wall; every line keeps its source messages. Nothing in this report
            was sent anywhere by the system.
          </p>
        </>
      )}
      {panel && <MessagePanel ids={panel.ids} title={panel.title} onClose={() => setPanel(null)} />}
    </div>
  )
}
