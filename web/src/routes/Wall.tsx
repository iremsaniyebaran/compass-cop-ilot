// Wall view /wall (feature 10, productContext.md -> Duvar): Do now · map + table · alert list · replay.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { hhmm } from '../api/format.ts'
import { lastSnapshot, openingAt, readRole, readScenario, rememberSnapshot, saveClock, saveScenario, scenarioRange } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import { planDraft } from '../api/format.ts'
import type { AlignMessage, AlignPlan, Alert, DraftAction, GeoJson, LiveMessage, Role, ScenarioInfo, Snapshot } from '../api/types.ts'
import AlignPanel from '../components/AlignPanel.tsx'
import BeliefGrid from '../components/BeliefGrid.tsx'
import IncidentStatus from '../components/IncidentStatus.tsx'
import OpenIncident from '../components/OpenIncident.tsx'
import AlertCard from '../components/AlertCard.tsx'
import AlertGroup from '../components/AlertGroup.tsx'
import AssetTable from '../components/AssetTable.tsx'
import EditDraftDialog from '../components/EditDraftDialog.tsx'
import GridMap from '../components/GridMap.tsx'
import LiveInputDialog from '../components/LiveInputDialog.tsx'
import MessagePanel from '../components/MessagePanel.tsx'
import ReplayBar, { type Speed } from '../components/ReplayBar.tsx'
import TopBar from '../components/TopBar.tsx'
import ThemeSwitch from '../components/ThemeSwitch.tsx'
import { party, plain } from '../api/plain.ts'
import { readTheme } from '../api/theme.ts'
import { withIncidents } from '../api/places.ts'
import { Link } from 'react-router'
import '../styles/wall.css'
import '../styles/wall-simple.css'

// the route is role-guarded (RequireRole); the fallback only serves the mock outside the router
const FALLBACK: Role = { level: 3, cell: 'Main crisis room', name: 'Crisis manager' }

type Props = { mock?: boolean }

export default function Wall({ mock = false }: Props) {
  const source = useData()
  const [role] = useState<Role>(() => readRole() ?? FALLBACK)
  const [offlineAt, setOfflineAt] = useState<string | null>(null)
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [scenario, setScenario] = useState(readScenario)
  const [chosenAt, setAt] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState<Speed>(60)
  const [snap, setSnap] = useState<Snapshot | null>(null)
  const [geo, setGeo] = useState<GeoJson>({ type: 'FeatureCollection', features: [] })
  const [error, setError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [mapFocus, setMapFocus] = useState<{ id: string | null; n: number }>({ id: null, n: 0 })
  const [rowFocus, setRowFocus] = useState<{ id: string | null; n: number }>({ id: null, n: 0 })
  const [panel, setPanel] = useState<{ ids: string[]; title: string } | null>(null)
  const [editing, setEditing] = useState<Alert | null>(null)
  const [tick, setTick] = useState(0)
  const [liveOpen, setLiveOpen] = useState(false)
  const [tab, setTab] = useState<'assets' | 'beliefs' | 'incidents'>('assets')
  const [plan, setPlan] = useState<AlignPlan | null>(null)
  const [editingPlan, setEditingPlan] = useState<AlignMessage | null>(null)
  const serverReplay = playing && !!source.replay
  // Elia look (feature 22): the same Wall, laid out simply: one list, one big map, the rest behind tabs
  const [eliaLook] = useState(() => readTheme() === 'elia')
  const [openItem, setOpenItem] = useState<string | null>(null)
  const [only, setOnly] = useState<'all' | 'red' | 'amber'>('all')
  const [drawer, setDrawer] = useState<'assets' | 'beliefs' | 'incidents' | 'plan' | null>(null)

  const info = scenarios.find((s) => s.id === scenario)
  const range = useMemo(() => (info ? scenarioRange(info) : null), [info])
  const at = chosenAt ?? (info ? openingAt(info) : null)

  useEffect(() => {
    if (at) saveClock(scenario, at) // Cell and Phone views follow this moment
  }, [scenario, at])

  useEffect(() => {
    source.scenarios().then(setScenarios, () => setError("Can't reach the COP-ilot server."))
  }, [source])

  useEffect(() => {
    source.geo(scenario).then(setGeo, () => undefined)
  }, [source, scenario])

  useEffect(() => {
    if (!at || serverReplay) return // during a server replay the WebSocket brings the snapshots
    let alive = true
    source.snapshot(scenario, at).then(
      (s) => {
        if (!alive) return
        setSnap(s)
        setError(null)
        setOfflineAt(null)
        rememberSnapshot(s)
      },
      () => {
        if (!alive) return
        const last = snap ?? lastSnapshot(scenario)
        if (last) {
          setSnap(last)
          setOfflineAt(last.at)
        }
        setError(`Can't reach the COP-ilot server. Showing last picture from ${hhmm(last?.at)}.`)
      },
    )
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source, scenario, at, tick, serverReplay])

  // replay: the server streams a Snapshot every second (API), or a local clock moves (mock)
  useEffect(() => {
    if (!playing || !range) return
    if (source.replay) {
      return source.replay(
        scenario,
        new Date(at ?? range.start).toISOString(),
        speed,
        (s) => {
          setSnap(s)
          setAt(s.at)
          setError(null)
        },
        (err) => {
          setPlaying(false)
          if (err) setError(err)
        },
      )
    }
    const id = window.setInterval(() => {
      setAt((cur) => {
        const next = new Date(new Date(cur ?? at ?? range.start).getTime() + speed * 1000)
        if (next.getTime() >= new Date(range.end).getTime()) {
          setPlaying(false)
          return range.end
        }
        return next.toISOString()
      })
    }, 1000)
    return () => window.clearInterval(id)
    // `at` only seeds the first tick; restarting the timer on every tick is not wanted
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, speed, range, source, scenario])

  const act = useCallback(
    (alert: Alert, kind: DraftAction, text?: string) => {
      if (!alert.draft || !snap) return
      source.act(scenario, kind, alert.draft, role, snap.at, text).then(
        () => setTick((n) => n + 1),
        (e: unknown) => setError(e instanceof Error && e.message ? e.message : 'Your action was not saved. Try again.'),
      )
    },
    [source, scenario, role, snap],
  )

  // a step a field team said is done but may not confirm: crisis management confirms it (kind step_report)
  const confirmStep = role.level >= 3
    ? (alert: Alert) => {
        if (!snap) return
        source.incidentAction(scenario, 'confirm_step', alert.id.slice('step_report:'.length), role, snap.at).then(
          () => setTick((n) => n + 1),
          (e: unknown) => setError(e instanceof Error && e.message ? e.message : 'Your action was not saved. Try again.'),
        )
      }
    : undefined

  useEffect(() => {
    if (!snap) return
    let alive = true
    source.align(scenario, snap.at).then((p) => alive && setPlan(p), () => alive && setPlan(null))
    return () => {
      alive = false
    }
  }, [source, scenario, snap, tick])

  const actPlan = (m: AlignMessage, kind: DraftAction, text?: string) => {
    if (!snap) return
    source.act(scenario, kind, planDraft(m), role, snap.at, text).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setError(e instanceof Error && e.message ? e.message : 'Your action was not saved. Try again.'),
    )
  }
  const approvedGaps = new Set(
    (plan?.messages ?? []).filter((m) => plan?.decided[m.id] && plan.decided[m.id].status !== 'reject_draft').flatMap((m) => m.closes_gaps),
  )

  const addLive = (msg: LiveMessage) => {
    setLiveOpen(false)
    source.live?.(scenario, msg).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setError(e instanceof Error ? e.message : 'The message was not saved. Try again.'),
    )
  }

  const names = useMemo(() => Object.fromEntries(geo.features.map((f) => [f.properties.asset_id, f.properties.name ?? f.properties.asset_id])), [geo])
  const status = useMemo(() => {
    const out: Record<string, string> = Object.fromEntries((snap?.assets ?? []).filter((a) => a.attribute === 'status').map((a) => [a.asset_id, a.value]))
    for (const i of snap?.incidents ?? []) if (i.location && !(i.asset_ids[0] in out)) out[i.asset_ids[0]] = 'field'
    return out
  }, [snap])
  const mapGeo = useMemo(() => withIncidents(geo, snap?.incidents), [geo, snap])
  const alerts = snap?.alerts ?? []
  // Do now: the first three of the server's order (life safety, red, amber; newest first), one per step or fact
  const doNow: Alert[] = []
  for (const a of alerts) {
    if (doNow.length === 3) break
    if (!a.group || !doNow.some((d) => d.group === a.group)) doNow.push(a)
  }
  const rest = alerts.filter((a) => !doNow.includes(a))
  // the list: cards about the same step or fact (one per party) become one group card, in the same order
  const listed: Alert[][] = []
  for (const a of rest) {
    const same = a.group ? listed.find((g) => g[0].group === a.group) : undefined
    if (same) same.push(a)
    else listed.push([a])
  }
  const openSource = (ids: string[], title = 'Sources') => setPanel({ ids, title })
  const openAssetSources = (id: string) => {
    const facts = (snap?.assets ?? []).filter((a) => a.asset_id === id)
    const ids = [...new Set(facts.flatMap((f) => f.supporting_claim_ids).map((c) => c.replace(/\/c\d+$/, '')))]
    openSource(ids, `Sources: ${names[id] ?? id}`)
  }
  // map -> table: show the asset's row (Assets tab, scrolled to the middle, briefly highlighted)
  const pickOnMap = (id: string) => {
    setSelected(id)
    setTab('assets')
    setRowFocus((f) => ({ id, n: f.n + 1 }))
  }
  // table -> map: fly to the asset and centre it; a second click on the selected row opens its sources
  const pickInTable = (id: string) => {
    if (id === selected) {
      openAssetSources(id)
      return
    }
    setSelected(id)
    setMapFocus((f) => ({ id, n: f.n + 1 }))
  }

  // every open item, one per step or fact, in the server's order (the classic Wall splits these into Do now + Alerts)
  const items: Alert[][] = []
  for (const a of alerts) {
    const same = a.group ? items.find((g) => g[0].group === a.group) : undefined
    if (same) same.push(a)
    else items.push([a])
  }
  const itemKey = (g: Alert[]) => g[0].group ?? g[0].id
  const nameOf = (id: string) => names[id] ?? id.replace(/^(system|area):/, '')
  const reds = items.filter((g) => g.some((a) => a.severity === 'red')).length
  const shown = items.filter((g) => only === 'all' || (only === 'red') === g.some((a) => a.severity === 'red'))
  const channelList = Object.entries(snap?.channels ?? {})
  const quiet = channelList.filter(([, h]) => h !== 'online')
  const openRow = (g: Alert[]) => {
    const k = itemKey(g)
    setOpenItem(openItem === k ? null : k)
    const asset = plain(g, nameOf).asset
    if (asset) {
      setSelected(asset)
      setMapFocus((f) => ({ id: asset, n: f.n + 1 }))
    }
  }
  const toggleDrawer = (d: NonNullable<typeof drawer>) => setDrawer(drawer === d ? null : d)

  if (eliaLook) {
    return (
      <div className="ws">
        <header className="ws-top">
          <span className="ws-brand"><span className="ws-stripe" aria-hidden="true" />COP-ilot</span>
          <select aria-label="Scenario" value={scenario} onChange={(e) => {
            saveScenario(e.target.value)
            setScenario(e.target.value)
            setAt(null)
            setSnap(null)
            setSelected(null)
            setOpenItem(null)
          }}>
            {scenarios.map((x) => <option key={x.id} value={x.id}>{x.id} {x.label}</option>)}
          </select>
          <time className="ws-clock" dateTime={snap?.at ?? at ?? undefined}>{hhmm(snap?.at ?? at)}</time>
          <span className={`ws-channels ${quiet.length ? 'warn' : ''}`} title={channelList.map(([c, h]) => `${c}: ${h}`).join(', ')}>
            <span className="ws-dot" aria-hidden="true" />
            {quiet.length
              ? `${quiet.map(([c, h]) => `${c} ${h === 'down' ? 'silent' : 'late'}`).join(', ')}`
              : `${channelList.length} channels online`}
          </span>
          <span className="ws-spacer" />
          <Link className="ws-link" to="/overview">Overview</Link>
          <ThemeSwitch className="btn small" />
          <Link className="ws-role" to="/" title="Switch role">{role.cell}</Link>
        </header>

        {mock && <p className="banner mock ws-banner">Mock data – not connected to the API.</p>}
        {offlineAt ? (
          <p className="banner mock ws-banner" role="status">Offline – showing {hhmm(offlineAt)}</p>
        ) : (
          error && <p className="banner ws-banner" role="alert">{error}</p>
        )}

        <main className="ws-main">
          <section className="ws-list" aria-labelledby="ws-list-title">
            <div className="ws-list-head">
              <h2 id="ws-list-title">Needs action</h2>
              <div className="ws-filter" role="tablist" aria-label="Filter">
                {([['all', `All ${items.length}`], ['red', `Act ${reds}`], ['amber', `Check ${items.length - reds}`]] as const).map(([v, label]) => (
                  <button key={v} type="button" role="tab" aria-selected={only === v} className={only === v ? 'on' : ''} onClick={() => setOnly(v)}>{label}</button>
                ))}
              </div>
            </div>
            <div className="ws-rows" aria-live="polite">
              {!snap && <p className="empty">Loading scenario…</p>}
              {snap && shown.length === 0 && <p className="empty">Nothing needs action right now.</p>}
              {shown.map((g) => {
                const k = itemKey(g)
                const red = g.some((a) => a.severity === 'red')
                const draft = g.find((a) => a.draft)?.draft ?? null
                const done = !!draft && draft.status !== 'proposed'
                const isOpen = openItem === k
                const p = plain(g, nameOf)
                return (
                  <div key={k} className={`ws-item ${isOpen ? 'open' : ''}`}>
                    <button type="button" className="ws-row" aria-expanded={isOpen} onClick={() => openRow(g)}>
                      <span className={`ws-sev ${done ? 'green' : red ? 'red' : 'amber'}`} aria-hidden="true" />
                      <span className="ws-row-text">
                        <span className="ws-row-title">{p.headline}</span>
                        <span className="ws-row-meta">
                          {red ? 'Act' : 'Check'} · {hhmm(g[0].created_at)}
                          {g[0].who_should_act ? ` · ${party(g[0].who_should_act)}` : ''}
                          {done ? ' · approved' : draft ? ' · draft ready' : ''}
                        </span>
                      </span>
                      <span className="ws-chev" aria-hidden="true">{isOpen ? '−' : '+'}</span>
                    </button>
                    {isOpen && (
                      <div className="ws-detail">
                        {g.map((a) => (
                          <AlertCard key={a.id} alert={a} onOpenSource={(ids) => openSource(ids)} onAct={act} onEdit={setEditing} onConfirmStep={confirmStep} />
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </section>

          <section className="ws-right">
            <div className={`ws-map ${drawer ? 'small' : ''}`}>
              <GridMap geo={mapGeo} status={status} selected={selected} focus={mapFocus} onSelect={(id) => {
                pickOnMap(id)
                setDrawer('assets')
              }} />
            </div>
            <div className="ws-tabs" role="tablist" aria-label="More">
              {([
                ['assets', 'Assets'],
                ['beliefs', 'Who knows what'],
                ['incidents', `Incidents${snap ? ` ${snap.incidents.length}` : ''}`],
                ['plan', plan ? `Fewest messages ${plan.messages.length}` : 'Fewest messages'],
              ] as const).map(([d, label]) => (
                <button key={d} type="button" role="tab" aria-selected={drawer === d} className={drawer === d ? 'on' : ''} onClick={() => toggleDrawer(d)}>
                  {label}
                </button>
              ))}
              {drawer && <button type="button" className="ws-close" onClick={() => setDrawer(null)} aria-label="Close panel">Close ×</button>}
            </div>
            {drawer && snap && (
              <div className="ws-drawer">
                {drawer === 'assets' && (
                  <AssetTable assets={snap.assets} names={names} at={snap.at} selected={selected} focus={rowFocus} onSelect={pickInTable} />
                )}
                {drawer === 'beliefs' && (
                  <BeliefGrid beliefs={snap.beliefs} names={names} approved={approvedGaps} onOpen={(ids, title) => openSource(ids, title)} />
                )}
                {drawer === 'incidents' && (
                  <div>
                    {snap.incidents.length === 0 && <p className="empty">No incident open.</p>}
                    <ul className="incident-list">
                      {snap.incidents.map((inc) => (
                        <li key={inc.id}><IncidentStatus inc={inc} at={snap.at} names={names} /></li>
                      ))}
                    </ul>
                    {!mock && (
                      <OpenIncident scenario={scenario} role={role} at={snap.at} onDone={() => setTick((n) => n + 1)} onError={setError} />
                    )}
                  </div>
                )}
                {drawer === 'plan' && (plan
                  ? <AlignPanel plan={plan} onAct={(m, kind) => actPlan(m, kind)} onEdit={setEditingPlan} />
                  : <p className="empty">No plan for this moment.</p>)}
              </div>
            )}
          </section>
        </main>

        {range && (
          <ReplayBar start={range.start} end={range.end} at={at ?? range.start} playing={playing} speed={speed}
            onPlay={setPlaying} onSpeed={setSpeed}
            onSeek={(iso) => {
              setPlaying(false)
              setAt(iso)
            }}
            liveEnabled={!!source.live}
            onLive={() => {
              setPlaying(false)
              setLiveOpen(true)
            }} />
        )}

        {panel && <MessagePanel ids={panel.ids} title={panel.title} onClose={() => setPanel(null)} />}
        {liveOpen && snap && <LiveInputDialog at={snap.at} onSave={addLive} onCancel={() => setLiveOpen(false)} />}
        {editingPlan && (
          <EditDraftDialog draft={planDraft(editingPlan)} onCancel={() => setEditingPlan(null)}
            onSave={(text) => {
              actPlan(editingPlan, 'edit_draft', text)
              setEditingPlan(null)
            }} />
        )}
        {editing?.draft && (
          <EditDraftDialog draft={editing.draft} onCancel={() => setEditing(null)}
            onSave={(text) => {
              act(editing, 'edit_draft', text)
              setEditing(null)
            }} />
        )}
      </div>
    )
  }

  return (
    <div className="wall">
      <TopBar
        scenarios={scenarios}
        scenario={scenario}
        onScenario={(id) => {
          saveScenario(id)
          setScenario(id)
          setAt(null)
          setSnap(null)
          setSelected(null)
        }}
        at={snap?.at ?? at}
        channels={snap?.channels ?? {}}
        role={role}
      />

      <section className="wall-donow" aria-live="polite" aria-labelledby="donow-title">
        {mock && <p className="banner mock" style={{ margin: '0 0 var(--sp-2)' }}>Mock data – the Wall is not connected to the API yet.</p>}
        {offlineAt ? (
          <p className="banner mock" role="status" style={{ margin: '0 0 var(--sp-2)' }}>Offline – showing {hhmm(offlineAt)}</p>
        ) : (
          error && <p className="banner" role="alert" style={{ margin: '0 0 var(--sp-2)' }}>{error}</p>
        )}
        <h2 id="donow-title" className="section-title">Do now</h2>
        {!snap ? (
          <div className="donow-row">
            <div className="skeleton" />
            <div className="skeleton" />
            <div className="skeleton" />
            <span className="dim">Loading scenario…</span>
          </div>
        ) : doNow.length === 0 ? (
          <p className="empty">Nothing needs action right now.</p>
        ) : (
          <div className="donow-row">
            {doNow.map((a) => (
              <AlertCard key={a.id} alert={a} onOpenSource={(ids) => openSource(ids)} onAct={act} onEdit={setEditing} onConfirmStep={confirmStep} />
            ))}
          </div>
        )}
      </section>

      <main className="wall-main">
        <div className={`wall-left ${tab === 'beliefs' ? 'grid-first' : ''}`}>
          <GridMap geo={mapGeo} status={status} selected={selected} focus={mapFocus} onSelect={pickOnMap} />
          <div className="panel table-panel">
            <div className="panel-tabs" role="tablist" aria-label="Table">
              <button type="button" role="tab" className="btn small" aria-selected={tab === 'assets'} aria-pressed={tab === 'assets'} onClick={() => setTab('assets')}>
                Assets
              </button>
              <button type="button" role="tab" className="btn small" aria-selected={tab === 'beliefs'} aria-pressed={tab === 'beliefs'} onClick={() => setTab('beliefs')}>
                Who knows what
              </button>
              <button type="button" role="tab" className="btn small" aria-selected={tab === 'incidents'} aria-pressed={tab === 'incidents'} onClick={() => setTab('incidents')}>
                Incidents{snap ? ` ${snap.incidents.length}` : ''}
              </button>
            </div>
            {snap && tab === 'assets' && (
              <AssetTable assets={snap.assets} names={names} at={snap.at} selected={selected} focus={rowFocus} onSelect={pickInTable} />
            )}
            {snap && tab === 'beliefs' && (
              <BeliefGrid beliefs={snap.beliefs} names={names} approved={approvedGaps} onOpen={(ids, title) => openSource(ids, title)} />
            )}
            {snap && tab === 'incidents' && (
              <div>
                {snap.incidents.length === 0 && <p className="empty">No incident open.</p>}
                <ul className="incident-list">
                  {snap.incidents.map((inc) => (
                    <li key={inc.id}><IncidentStatus inc={inc} at={snap.at} names={names} /></li>
                  ))}
                </ul>
                {!mock && (
                  <OpenIncident scenario={scenario} role={role} at={snap.at} onDone={() => setTick((n) => n + 1)}
                    onError={setError} />
                )}
              </div>
            )}
          </div>
        </div>
        <div className="panel alerts-panel">
          <div className="alert-list">
            {plan && <AlignPanel plan={plan} onAct={(m, kind) => actPlan(m, kind)} onEdit={setEditingPlan} />}
            <h2 className="section-title">Alerts {listed.length > 0 && <span className="dim mono">{listed.length}</span>}</h2>
            {snap && listed.length === 0 && <p className="empty">Nothing else right now.</p>}
            {listed.map((g) =>
              g.length > 1 ? (
                <AlertGroup key={g[0].group} alerts={g} onOpenSource={(ids) => openSource(ids)} onAct={act} onEdit={setEditing} />
              ) : (
                <AlertCard key={g[0].id} alert={g[0]} compact onOpenSource={(ids) => openSource(ids)} onAct={act} onEdit={setEditing} onConfirmStep={confirmStep} />
              ),
            )}
          </div>
        </div>
      </main>

      {range && (
        <ReplayBar
          start={range.start}
          end={range.end}
          at={at ?? range.start}
          playing={playing}
          speed={speed}
          onPlay={setPlaying}
          onSpeed={setSpeed}
          onSeek={(iso) => {
            setPlaying(false)
            setAt(iso)
          }}
          liveEnabled={!!source.live}
          onLive={() => {
            setPlaying(false)
            setLiveOpen(true)
          }}
        />
      )}

      {panel && <MessagePanel ids={panel.ids} title={panel.title} onClose={() => setPanel(null)} />}
      {liveOpen && snap && <LiveInputDialog at={snap.at} onSave={addLive} onCancel={() => setLiveOpen(false)} />}
      {editingPlan && (
        <EditDraftDialog
          draft={planDraft(editingPlan)}
          onCancel={() => setEditingPlan(null)}
          onSave={(text) => {
            actPlan(editingPlan, 'edit_draft', text)
            setEditingPlan(null)
          }}
        />
      )}
      {editing?.draft && (
        <EditDraftDialog
          draft={editing.draft}
          onCancel={() => setEditing(null)}
          onSave={(text) => {
            act(editing, 'edit_draft', text)
            setEditing(null)
          }}
        />
      )}
    </div>
  )
}
