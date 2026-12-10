// Scorecard /scorecard (feature 14, productContext.md -> Karne): Elia's 7 measures + decision-minutes,
// columns S1 (golden) · S2 (blind) · S3 (blind). A blind column reads "Not run yet" until its one run.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { hhmm } from '../api/format.ts'
import { useData } from '../api/source.tsx'
import type { Measure, ScenarioInfo, Scorecard } from '../api/types.ts'
import StatusDot from '../components/StatusDot.tsx'
import '../styles/wall.css'
import '../styles/scorecard.css'

const ROWS: { id: string; label: string; target: string }[] = [
  { id: 'traceability', label: 'Traceability', target: '100%' },
  { id: 'conflict_detection', label: 'Conflict detection', target: '100%' },
  { id: 'false_alarms', label: 'False alarms', target: '0' },
  { id: 'teams_up_to_date', label: 'Teams up to date', target: '0' },
  { id: 'map_coherence', label: 'Map coherence', target: '0' },
  { id: 'handover_quality', label: 'Handover quality', target: '100%' },
  { id: 'time_to_understand', label: 'Time to understand', target: 'one screen' },
  { id: 'decision_minutes', label: 'Decision-minutes on wrong information (without tool / with tool)', target: 'lower with the tool' },
]

function Cell({ m }: { m: Measure | undefined }) {
  if (!m) return <span className="dim">–</span>
  return (
    <div className="sc-cell">
      <span className="sc-value mono">
        {m.ok !== null && <StatusDot color={m.ok ? 'green' : 'amber'} label="" />}
        {m.value}
      </span>
      {m.detail && <span className="sc-detail">{m.detail}</span>}
    </div>
  )
}

type Props = { mock?: boolean }

export default function ScorecardPage({ mock = false }: Props) {
  const source = useData()
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [card, setCard] = useState<Scorecard | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([source.scenarios(), source.scorecard()]).then(
      ([s, c]) => {
        setScenarios(s)
        setCard(c)
      },
      (e: unknown) => setError(e instanceof Error ? e.message : "Can't reach the COP-ilot server."),
    )
  }, [source])

  return (
    <div className="scorecard">
      <header className="cu-top">
        <Link className="brand" to="/" title="Who are you?">
          COP-ilot
        </Link>
        <h1 className="cu-title">Scorecard</h1>
        <span className="dim">Elia's seven measures, computed by the tool from its own findings.</span>
      </header>
      {mock && <p className="banner mock">Mock data – this page is not connected to the API yet.</p>}
      {error && <p className="banner" role="alert">{error}</p>}
      {!card ? (
        !error && <p className="empty">Loading scenario…</p>
      ) : (
        <div className="panel sc-panel">
          <table className="sc-table">
            <thead>
              <tr>
                <th scope="col">Measure</th>
                <th scope="col">Target</th>
                {scenarios.map((s) => {
                  const score = card[s.id]
                  const kind = s.id === 'S1' ? 'golden' : 'blind'
                  return (
                    <th key={s.id} scope="col">
                      {s.id} ({kind}) <span className="dim">{s.label}</span>
                      {score && score.status !== 'not_run' && <span className="dim mono"> · as of {hhmm(score.as_of)}</span>}
                    </th>
                  )
                })}
              </tr>
            </thead>
            <tbody>
              {ROWS.map((r) => (
                <tr key={r.id}>
                  <th scope="row">{r.label}</th>
                  <td className="mono dim">{r.target}</td>
                  {scenarios.map((s) => {
                    const score = card[s.id]
                    return (
                      <td key={s.id}>
                        {!score || score.status === 'not_run' ? (
                          <span className="dim">Not run yet</span>
                        ) : (
                          <Cell m={score.measures.find((m) => m.id === r.id)} />
                        )}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="dim sc-foot">
        S1 is scored against our own answer key; S2 and S3 run once, blind, and are reported as they come out.{' '}
        <Link to="/catchup">I just walked in →</Link>
      </p>
    </div>
  )
}
