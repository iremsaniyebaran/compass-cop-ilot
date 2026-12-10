// Simple Wall (preview at /onizleme): one thing at a time, in plain words. The same live picture as the Wall
// (same API, same rules, same order): the first card is the Wall's first "Do now", the next two follow, the rest
// waits under "Details". Nothing here is staged for a demo; move the clock and the cards follow the replay.
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { hhmm, longDate } from '../api/format.ts'
import { knows, plain } from '../api/plain.ts'
import { withIncidents } from '../api/places.ts'
import { readRole, saveClock, scenarioRange } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { Alert, GeoJson, Role } from '../api/types.ts'
import { useScenario } from '../api/useScenario.ts'
import { useSnapshot } from '../api/useSnapshot.ts'
import GridMap from '../components/GridMap.tsx'
import '../styles/wall.css'
import '../styles/simple.css'

const LANG: Record<string, string> = { nl: 'Dutch', fr: 'French', en: 'English' }

export default function SimplePage() {
  const source = useData()
  const role = readRole() as Role
  const { scenarios, scenario, setScenario, at, info } = useScenario()
  const [chosen, setChosen] = useState<string | null>(null)
  const now = chosen ?? at
  const [tick, setTick] = useState(0)
  const got = useSnapshot(scenario, now, tick)
  const error = got.error
  // a failed load (S3 not prepared) must not leave the last scenario's picture on screen
  const snap = error ? null : got.snap
  const [geo, setGeo] = useState<GeoJson>({ type: 'FeatureCollection', features: [] })
  const [pick, setPick] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'red' | 'amber'>('all')
  const [page, setPage] = useState(0)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    source.geo(scenario).then(setGeo, () => undefined)
  }, [source, scenario])

  const names = useMemo(() => Object.fromEntries(geo.features.map((f) => [f.properties.asset_id, f.properties.name ?? f.properties.asset_id])), [geo])
  const name = (id: string) => names[id] ?? id.replace(/^system:/, '')
  const status = useMemo(() => {
    const out: Record<string, string> = Object.fromEntries((snap?.assets ?? []).filter((a) => a.attribute === 'status').map((a) => [a.asset_id, a.value]))
    for (const i of snap?.incidents ?? []) if (i.location && !(i.asset_ids[0] in out)) out[i.asset_ids[0]] = 'field'
    return out
  }, [snap])
  const mapGeo = useMemo(() => withIncidents(geo, snap?.incidents), [geo, snap])

  // cards: the Wall's order, one card per step or fact
  const groups: Alert[][] = []
  for (const a of snap?.alerts ?? []) {
    const g = a.group ? groups.find((x) => x[0].group === a.group) : undefined
    if (g) g.push(a)
    else groups.push([a])
  }
  const key = (g: Alert[]) => g[0].group ?? g[0].id
  const current = groups.find((g) => key(g) === pick) ?? groups[0]
  const rest = groups.filter((g) => g !== current)
  const next = rest.slice(0, 2)
  // every open item, paged, beside the map: picking one puts it in the big card, the page does not move
  const PAGE = 6
  const listed = groups.filter((g) => filter === 'all' || g[0].severity === filter)
  const pages = Math.max(1, Math.ceil(listed.length / PAGE))
  const shownPage = Math.min(page, pages - 1)
  const pageItems = listed.slice(shownPage * PAGE, shownPage * PAGE + PAGE)
  const reds = groups.filter((g) => g[0].severity === 'red').length
  const card = current ? plain(current, name) : null
  const who = current && snap ? knows(current, snap.incidents, snap.beliefs) : []
  const draft = current?.find((a) => a.draft)?.draft ?? null
  const approved = draft && draft.status !== 'proposed'

  const focusId = card?.asset ?? null
  const focus = useMemo(() => ({ id: focusId, n: 0 }), [focusId])     // a new card flies the map to its asset

  const range = info ? scenarioRange(info) : null
  const s0 = range ? new Date(range.start).getTime() : 0
  const total = range ? Math.round((new Date(range.end).getTime() - s0) / 60000) : 0
  const pos = range && now ? Math.round((new Date(now).getTime() - s0) / 60000) : 0
  const moveTo = (minutes: number) => {
    const t = new Date(s0 + minutes * 60000).toISOString()
    setChosen(t)
    saveClock(scenario, t)
    setPick(null)
  }

  const approve = () => {
    if (!draft || !snap) return
    source.act(scenario, 'approve_draft', draft, role, snap.at).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setProblem(e instanceof Error ? e.message : 'Not saved. Try again.'),
    )
  }

  return (
    <div className="simple">
      <header className="sw-top">
        <span className="sw-clock mono">{hhmm(snap?.at ?? now)}</span>
        <select aria-label="Scenario" value={scenario} onChange={(e) => {
          setScenario(e.target.value)
          setChosen(null)
          setPick(null)
        }}>
          {scenarios.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
        </select>
        {info && <span className="dim">{longDate(info.date)}</span>}
        {range && (
          <input className="sw-time" type="range" min={0} max={total} value={Math.min(Math.max(pos, 0), total)}
            aria-label="Time" aria-valuetext={hhmm(now)} onChange={(e) => moveTo(Number(e.target.value))} />
        )}
        <Link className="sw-full" to="/wall">Full Wall →</Link>
      </header>
      {problem && <p className="banner" role="alert">{problem}</p>}

      <main className="sw-main">
        <section className="sw-left">
          {!snap ? (
            error ? <div className="sw-now calm"><h1>No picture for this scenario</h1><p className="dim">{error}</p></div> : <p className="empty">Loading…</p>
          ) : !card || !current ? (
            <div className="sw-now calm"><h1>Nothing needs you right now</h1><p className="dim">Every team works from the same picture.</p></div>
          ) : (
            <article className={`sw-now ${approved ? 'ok' : current[0].severity}`}>
              <p className="sw-tag">
                {approved
                  ? <span className="ok-text">Approved by {draft?.approved_by} · send it from your usual channel</span>
                  : <span className={current[0].severity === 'red' ? 'red-text' : 'amber-text'}>{current[0].severity === 'red' ? 'Act now' : 'Check'}</span>}
              </p>
              <h1>{card.headline}</h1>
              <p className="sw-body">{card.body}</p>
              {who.length > 0 && (
                <>
                  <p className="sw-label">Who knows</p>
                  <ul className="sw-who">
                    {who.map((k) => (
                      <li key={k.who} className={approved && k.state !== 'knows' ? 'knows' : k.state}>
                        <span className="sw-dot" aria-hidden="true" />{k.who}
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {draft && (
                <div className="sw-draft">
                  <p className="sw-label">Ready message to {draft.to} · {LANG[draft.lang] ?? draft.lang}</p>
                  <p>“{draft.text}”</p>
                </div>
              )}
              {draft && !approved && (
                <div className="sw-actions">
                  <button type="button" className="btn primary" onClick={approve}>Approve message</button>
                  <span className="dim">You send it from your usual channel. Nothing goes out by itself.</span>
                </div>
              )}
            </article>
          )}

          {next.length > 0 && <p className="sw-label sw-next-label">Next</p>}
          <div className="sw-next">
            {next.map((g) => {
              const p = plain(g, name)
              return (
                <button type="button" key={key(g)} className={`sw-small ${g[0].severity}`} onClick={() => setPick(key(g))}>
                  <span className="sw-tag">{g[0].severity === 'red' ? 'Act' : 'Check'}</span>
                  <strong>{p.headline}</strong>
                  <span className="dim">{p.body}</span>
                </button>
              )
            })}
          </div>
        </section>

        <section className="sw-right">
          <div className="sw-map">
            <GridMap geo={mapGeo} status={status} selected={focusId} focus={focus} onSelect={() => undefined} />
          </div>
          <div className="sw-list panel">
            <div className="sw-list-head">
              <strong>All open items <span className="dim mono">{groups.length}</span></strong>
              <div className="sw-filter" role="tablist" aria-label="Filter">
                {([['all', 'All'], ['red', `Act ${reds}`], ['amber', `Check ${groups.length - reds}`]] as const).map(([v, label]) => (
                  <button key={v} type="button" role="tab" aria-selected={filter === v}
                    className={`btn small ${filter === v ? 'on' : ''}`} onClick={() => { setFilter(v); setPage(0) }}>
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <ul className="sw-rows">
              {pageItems.map((g) => {
                const p = plain(g, name)
                const on = g === current
                return (
                  <li key={key(g)}>
                    <button type="button" className={`sw-row ${g[0].severity} ${on ? 'on' : ''}`} aria-current={on || undefined}
                      title={`${p.headline}. ${p.body}`} onClick={() => setPick(key(g))}>
                      <span className="sw-row-title">{p.headline}</span>
                      <span className="sw-row-meta dim">{g[0].severity === 'red' ? 'Act' : 'Check'} · since {hhmm(g[0].created_at)}</span>
                    </button>
                  </li>
                )
              })}
              {pageItems.length === 0 && <li className="empty">Nothing in this filter.</li>}
            </ul>
            <div className="sw-pager">
              <button type="button" className="btn small" aria-label="Previous page" disabled={shownPage === 0}
                onClick={() => setPage(shownPage - 1)}>‹</button>
              <span className="dim mono">{shownPage + 1} / {pages}</span>
              <button type="button" className="btn small" aria-label="Next page" disabled={shownPage >= pages - 1}
                onClick={() => setPage(shownPage + 1)}>›</button>
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
