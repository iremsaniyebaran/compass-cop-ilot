// Overview (/overview, feature 22, option D in docs/ui-prototypes.html): a light, Elia-coloured dashboard for the
// pitch. Four numbers on top, then "Needs action" beside "Who knows what". Same live picture as the Wall (same API,
// same rules, same order, same replay clock); the Wall and /onizleme stay as they are. Numbers come from the
// snapshot only: nothing here is staged.
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { hhmm, longDate, minutesBetween } from '../api/format.ts'
import { knows, party, plain } from '../api/plain.ts'
import { readRole, saveClock, scenarioRange } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { Alert, Belief, GeoJson, Role, Snapshot } from '../api/types.ts'
import { useScenario } from '../api/useScenario.ts'
import { useSnapshot } from '../api/useSnapshot.ts'
import ThemeSwitch from '../components/ThemeSwitch.tsx'
import '../styles/overview.css'

const LANG: Record<string, string> = { nl: 'Dutch', fr: 'French', en: 'English' }
const CHANNEL: Record<string, string> = { online: 'Online', late: 'Late', down: 'Silent' }

type CellState = { cell: string; state: 'knows' | 'old' | 'unaware'; facts: number; behind: number }

/** One row per cell: the worst of what it holds on facts it needs (grey beats amber beats green). */
function cellsOf(beliefs: Belief[]): CellState[] {
  const by = new Map<string, Belief[]>()
  for (const b of beliefs) by.set(b.cell, [...(by.get(b.cell) ?? []), b])
  const rank = { unaware: 0, old: 1, knows: 2 } as const
  return [...by.entries()]
    .map(([cell, bs]): CellState => {
      const needed = bs.filter((b) => b.needs_to_know || b.level > 0)
      const behind = needed.filter((b) => !b.current)
      const state = behind.some((b) => b.level === 0) ? 'unaware' : behind.length ? 'old' : 'knows'
      return { cell, state, facts: needed.length, behind: behind.length }
    })
    .sort((a, b) => rank[a.state] - rank[b.state] || b.behind - a.behind || a.cell.localeCompare(b.cell))
}

/** Minutes that decisions currently at risk have been running on information that has since changed. */
function decisionMinutes(snap: Snapshot): { minutes: number; count: number } {
  const risky = (snap.decisions ?? []).filter((d) => d.status === 'at_risk' && d.at_risk_since)
  const minutes = risky.reduce((sum, d) => sum + Math.max(0, minutesBetween(d.at_risk_since as string, snap.at)), 0)
  return { minutes: Math.round(minutes), count: risky.length }
}

export default function OverviewPage() {
  const source = useData()
  const role = readRole() as Role
  const { scenarios, scenario, setScenario, at, info } = useScenario()
  const [chosen, setChosen] = useState<string | null>(null)
  const now = chosen ?? at
  const [tick, setTick] = useState(0)
  const got = useSnapshot(scenario, now, tick)
  const snap = got.error ? null : got.snap
  const [open, setOpen] = useState<string | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  const [geo, setGeo] = useState<GeoJson>({ type: 'FeatureCollection', features: [] })
  useEffect(() => {
    source.geo(scenario).then(setGeo, () => undefined)
  }, [source, scenario])
  const names = useMemo(() => Object.fromEntries(geo.features.map((f) => [f.properties.asset_id, f.properties.name ?? f.properties.asset_id])), [geo])
  const name = (id: string) => names[id] ?? id.replace(/^(system|area):/, '').replace(/_/g, ' ')

  // cards in the Wall's order, one per step or fact
  const groups = useMemo(() => {
    const out: Alert[][] = []
    for (const a of snap?.alerts ?? []) {
      const g = a.group ? out.find((x) => x[0].group === a.group) : undefined
      if (g) g.push(a)
      else out.push([a])
    }
    return out
  }, [snap])
  const key = (g: Alert[]) => g[0].group ?? g[0].id
  const acts = groups.filter((g) => g[0].severity === 'red').length
  const drafts = groups.filter((g) => g.some((a) => a.draft && a.draft.status === 'proposed')).length
  const cells = useMemo(() => cellsOf(snap?.beliefs ?? []), [snap])
  const outOfSync = cells.filter((c) => c.state !== 'knows').length
  const dm = snap ? decisionMinutes(snap) : { minutes: 0, count: 0 }
  const channels = Object.entries(snap?.channels ?? {})
  const online = channels.filter(([, h]) => h === 'online').length
  const notOnline = channels.filter(([, h]) => h !== 'online')
  const incidents = snap?.incidents ?? []

  const range = info ? scenarioRange(info) : null
  const s0 = range ? new Date(range.start).getTime() : 0
  const total = range ? Math.round((new Date(range.end).getTime() - s0) / 60000) : 0
  const pos = range && now ? Math.round((new Date(now).getTime() - s0) / 60000) : 0
  const moveTo = (minutes: number) => {
    const t = new Date(s0 + minutes * 60000).toISOString()
    setChosen(t)
    saveClock(scenario, t)
  }

  const approve = (g: Alert[]) => {
    const draft = g.find((a) => a.draft)?.draft
    if (!draft || !snap) return
    source.act(scenario, 'approve_draft', draft, role, snap.at).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setProblem(e instanceof Error ? e.message : 'Your action was not saved. Try again.'),
    )
  }
  const confirmStep = (a: Alert) => {
    if (!snap) return
    source.incidentAction(scenario, 'confirm_step', a.id.slice('step_report:'.length), role, snap.at).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setProblem(e instanceof Error ? e.message : 'Your action was not saved. Try again.'),
    )
  }
  const firstDraft = groups.find((g) => g.some((a) => a.draft && a.draft.status === 'proposed'))

  return (
    <div className="ov">
      <header className="ov-head">
        <div className="ov-bar">
          <span className="ov-stripe" aria-hidden="true" />
          <strong>COP-ilot</strong>
          <span className="ov-slash">/</span>
          <select aria-label="Scenario" value={scenario} onChange={(e) => { setScenario(e.target.value); setChosen(null); setOpen(null) }}>
            {scenarios.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </select>
          <span className="ov-slash">/</span>
          <span className="ov-clock mono">{hhmm(snap?.at ?? now)}</span>
          {info && <span className="ov-dim">{longDate(info.date)}</span>}
          <span className="ov-role">{role ? `${role.cell} · Level ${role.level}` : 'Mock data'}</span>
          <ThemeSwitch className="ov-btn" />
        </div>
        <nav className="ov-tabs" aria-label="Views">
          <span className="on" aria-current="page">Overview</span>
          <Link to="/wall">Full Wall</Link>
          <Link to="/onizleme">Simple</Link>
          <Link to="/catchup">I just walked in</Link>
          <Link to="/report">Report</Link>
          <Link to="/scorecard">Scorecard</Link>
        </nav>
      </header>

      <main className="ov-wrap">
        <div className="ov-title">
          <h1>Overview</h1>
          <div className="ov-title-actions">
            <Link className="ov-btn" to="/catchup">I just walked in</Link>
            {firstDraft && (
              <button type="button" className="ov-btn primary" onClick={() => setOpen(key(firstDraft))}>
                Review {drafts} draft{drafts === 1 ? '' : 's'}
              </button>
            )}
          </div>
        </div>

        {range && (
          <div className="ov-time">
            <span className="mono ov-dim">{hhmm(range.start)}</span>
            <input type="range" min={0} max={total} value={Math.min(Math.max(pos, 0), total)} aria-label="Replay time"
              aria-valuetext={hhmm(now)} onChange={(e) => moveTo(Number(e.target.value))} />
            <span className="mono ov-dim">{hhmm(range.end)}</span>
          </div>
        )}
        {problem && <p className="ov-banner" role="alert">{problem}</p>}

        {!snap ? (
          <p className="ov-empty">{got.error ? `No picture for this scenario. ${got.error}` : 'Loading scenario…'}</p>
        ) : (
          <>
            <section className="ov-stats" aria-label="Summary">
              <div className="ov-stat">
                <span className="ov-dim">Actions needed</span>
                <b className={acts ? 'red' : 'green'}>{acts}</b>
                <span className="ov-dim">{groups.length - acts} more to check</span>
              </div>
              <div className="ov-stat">
                <span className="ov-dim">Cells out of sync</span>
                <b className={outOfSync ? 'amber' : 'green'}>{outOfSync}</b>
                <span className="ov-dim">of {cells.length} cells</span>
              </div>
              <div className="ov-stat">
                <span className="ov-dim">Decision-minutes at risk</span>
                <b>{dm.minutes}</b>
                <span className="ov-dim">{dm.count} decision{dm.count === 1 ? '' : 's'} on changed information</span>
              </div>
              <div className="ov-stat">
                <span className="ov-dim">Channels online</span>
                <b className={notOnline.length ? 'amber' : 'green'}>{online}/{channels.length}</b>
                <span className="ov-dim">
                  {notOnline.length ? notOnline.map(([c, h]) => `${c} ${CHANNEL[h].toLowerCase()}`).join(', ') : 'all sending heartbeats'}
                </span>
              </div>
            </section>

            <div className="ov-cols">
              <section className="ov-card" aria-label="Needs action">
                <div className="ov-card-head"><strong>Needs action</strong><span className="ov-dim">AI drafts, a person approves</span></div>
                {groups.length === 0 && <p className="ov-empty">Nothing needs action right now.</p>}
                {groups.slice(0, 8).map((g) => {
                  const p = plain(g, name)
                  const draft = g.find((a) => a.draft)?.draft ?? null
                  const done = draft && draft.status !== 'proposed'
                  const isOpen = open === key(g)
                  const who = isOpen ? knows(g, snap.incidents, snap.beliefs) : []
                  return (
                    <div key={key(g)} className={`ov-item ${isOpen ? 'open' : ''}`}>
                      <div className="ov-item-row">
                        <span className={`ov-dot ${done ? 'green' : g[0].severity}`} aria-hidden="true" />
                        <button type="button" className="ov-item-main" onClick={() => setOpen(isOpen ? null : key(g))} aria-expanded={isOpen}>
                          <span className="ov-item-title">{p.headline}</span>
                          <span className="ov-item-sub mono">
                            {g[0].severity === 'red' ? 'Act' : 'Check'} · since {hhmm(g[0].created_at)}
                            {g[0].who_should_act ? ` · ${party(g[0].who_should_act)}` : ''}
                          </span>
                        </button>
                        {g[0].kind === 'step_report' && role?.level >= 3 ? (
                          <button type="button" className="ov-btn primary" onClick={() => confirmStep(g[0])}>Confirm step</button>
                        ) : done ? (
                          <span className="ov-ok">Approved</span>
                        ) : (
                          <button type="button" className={`ov-btn ${draft ? 'primary' : ''}`} onClick={() => setOpen(isOpen ? null : key(g))}>
                            {draft ? 'Review draft' : 'Details'}
                          </button>
                        )}
                      </div>
                      {isOpen && (
                        <div className="ov-detail">
                          <p>{p.body}</p>
                          {g[0].decision_at_risk && <p><span className="ov-dim">Decision at risk: </span>{g[0].decision_at_risk}</p>}
                          {who.length > 0 && (
                            <ul className="ov-who">
                              {who.map((k) => <li key={k.who} className={k.state}><span className="ov-dot" aria-hidden="true" />{k.who}</li>)}
                            </ul>
                          )}
                          {draft && (
                            <div className="ov-draft">
                              <span className="ov-dim">Draft to {draft.to} · {LANG[draft.lang] ?? draft.lang}</span>
                              <p>“{draft.text}”</p>
                              {done ? (
                                <p className="ov-ok">Approved by {draft.approved_by} at {hhmm(draft.approved_at)}. Not sent automatically: send it from your usual channel.</p>
                              ) : (
                                <div className="ov-actions">
                                  <button type="button" className="ov-btn primary" onClick={() => approve(g)}>Approve</button>
                                  <Link className="ov-btn" to="/wall">Edit on the Wall</Link>
                                  <span className="ov-dim">Nothing goes out by itself.</span>
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
                {groups.length > 8 && <Link className="ov-more" to="/wall">{groups.length - 8} more on the Wall →</Link>}
              </section>

              <div className="ov-side">
                <section className="ov-card" aria-label="Who knows what">
                  <div className="ov-card-head"><strong>Who knows what</strong><span className="ov-dim">{cells.length} cells</span></div>
                  {cells.length === 0 && <p className="ov-empty">Nothing has changed yet: everyone works from the same picture.</p>}
                  {cells.map((c) => (
                    <div key={c.cell} className="ov-line">
                      <span>{party(c.cell)}</span>
                      <span className={`ov-state ${c.state}`}>
                        <span className="ov-dot" aria-hidden="true" />
                        {c.state === 'knows' ? 'Up to date' : c.state === 'old' ? `Outdated (${c.behind})` : `Not told (${c.behind})`}
                      </span>
                    </div>
                  ))}
                </section>

                <section className="ov-card" aria-label="Incidents">
                  <div className="ov-card-head"><strong>Incidents</strong><span className="ov-dim">checklist steps</span></div>
                  {incidents.length === 0 && <p className="ov-empty">No incident open.</p>}
                  {incidents.map((i) => {
                    const done = i.steps.filter((s) => s.passed_at).length
                    const all = i.checklist.steps.length
                    const nextStep = i.checklist.steps.find((st) => !i.steps.find((s) => s.step_id === st.id && s.passed_at))
                    return (
                      <div key={i.id} className="ov-inc">
                        <div className="ov-line">
                          <span>{i.checklist.label}<span className="ov-dim"> · {i.asset_ids.map(name).join(', ')}</span></span>
                          <span className="mono ov-dim">{done}/{all}</span>
                        </div>
                        <div className="ov-steps" aria-hidden="true">
                          {i.checklist.steps.map((st) => (
                            <i key={st.id} className={i.steps.find((s) => s.step_id === st.id && s.passed_at) ? 'done' : st === nextStep ? 'next' : ''} />
                          ))}
                        </div>
                        {nextStep && <span className="ov-dim ov-next">Next: {nextStep.label}{i.eta ? ` · expected end ${hhmm(i.eta)}` : ''}</span>}
                      </div>
                    )
                  })}
                </section>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  )
}
