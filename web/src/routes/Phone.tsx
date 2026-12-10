// Phone view /phone (feature 15, productContext.md -> Telefon): one column, only the field team's incidents.
// Stage list (✓ passed, ● next, ○ waiting; late notification in red), then the cards for the team.
import { useId, useState } from 'react'
import { duration, hhmm, minutesBetween } from '../api/format.ts'
import { FIELD_TEAMS, readRole } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { Alert, DraftAction, Incident, IncidentAction, Role } from '../api/types.ts'
import { useScenario } from '../api/useScenario.ts'
import { useSnapshot } from '../api/useSnapshot.ts'
import AlertCard from '../components/AlertCard.tsx'
import EditDraftDialog from '../components/EditDraftDialog.tsx'
import IncidentStatus from '../components/IncidentStatus.tsx'
import MessagePanel from '../components/MessagePanel.tsx'
import OpenIncident from '../components/OpenIncident.tsx'
import SourceChip from '../components/SourceChip.tsx'
import TopBar from '../components/TopBar.tsx'
import '../styles/wall.css'
import '../styles/views.css'

/** The field card for an incident: what the team may now do, from the latest passed step only. */
function fieldCard(inc: Incident, at: string): { text: string; ids: string[]; when: string } | null {
  const passed = inc.steps.filter((s) => s.passed_at && s.passed_at <= at)
  if (passed.length === 0) return null
  const last = passed.reduce((a, b) => ((a.passed_at ?? '') >= (b.passed_at ?? '') ? a : b))
  const label = inc.checklist.steps.find((s) => s.id === last.step_id)?.label ?? last.step_id
  const asset = inc.asset_ids[0]
  const text = last.step_id === 'earthed' ? `${asset} is earthed. You may approach.` : `${asset}: ${label}.`
  return { text, ids: last.evidence_message_ids, when: last.passed_at ?? at }
}

function Stages({ inc, at, onDone }: { inc: Incident; at: string; onDone?: (stepId: string) => void }) {
  const state = Object.fromEntries(inc.steps.map((s) => [s.step_id, s]))
  const next = inc.checklist.steps.find((s) => !state[s.id]?.passed_at || (state[s.id].passed_at ?? '') > at)?.id
  return (
    <ol className="stages" aria-label={`Stage: ${inc.asset_ids[0]}`}>
      {inc.checklist.steps.map((s) => {
        const st = state[s.id]
        const done = !!st?.passed_at && st.passed_at <= at
        const mark = done ? '✓' : s.id === next ? '●' : '○'
        const cls = done ? 'done' : s.id === next ? 'next' : 'wait'
        return (
          <li key={s.id} className={cls}>
            <span className="stage-mark" aria-hidden="true">{mark}</span>
            <span>{s.label.replace(/\s*\([^)]*\)/g, '')}</span>
            {done && <span className="mono dim"> {hhmm(st.passed_at)}{st.by_hand ? ` · ${st.confirmed_by}` : ''}</span>}
            {!done && st?.reported_by && (
              <span className="stage-sent">Sent to crisis management · {hhmm(st.reported_at)}</span>
            )}
            {!done && !st?.reported_by && onDone && (
              <button type="button" className="btn small stage-done" onClick={() => onDone(s.id)}
                aria-label={`Mark done: ${s.label}`}>
                Done
              </button>
            )}
          </li>
        )
      })}
    </ol>
  )
}

/** The expected end, given by the team on site (HH:MM). */
function EtaForm({ onSet }: { onSet: (eta: string) => void }) {
  const [eta, setEta] = useState('')
  const id = useId()
  return (
    <form className="eta-form" onSubmit={(e) => { e.preventDefault(); if (eta) onSet(eta) }}>
      <label className="dim" htmlFor={id}>Expected end</label>
      <input id={id} type="time" value={eta} onChange={(e) => setEta(e.target.value)} />
      <button type="submit" className="btn small" disabled={!eta}>Set</button>
    </form>
  )
}

export default function PhonePage({ mock = false }: { mock?: boolean }) {
  const source = useData()
  const role = readRole() as Role
  const regional = FIELD_TEAMS[role.cell] ?? role.cell
  const { scenarios, scenario, setScenario, at } = useScenario()
  const [tick, setTick] = useState(0)
  const { snap, offlineAt, error } = useSnapshot(scenario, at, tick)
  const [panel, setPanel] = useState<string[] | null>(null)
  const [editing, setEditing] = useState<Alert | null>(null)

  const [problem, setProblem] = useState<string | null>(null)
  const refresh = () => {
    setProblem(null)
    setTick((n) => n + 1)
  }
  const step = (kind: IncidentAction, target: string, payload?: Record<string, string>) => {
    if (!snap) return
    source.incidentAction(scenario, kind, target, role, snap.at, payload).then(refresh, (e: Error) => setProblem(e.message))
  }

  const act = (alert: Alert, kind: DraftAction, text?: string) => {
    if (!alert.draft || !snap) return
    source.act(scenario, kind, alert.draft, role, snap.at, text).then(() => setTick((n) => n + 1), () => undefined)
  }

  const now = snap?.at ?? at ?? ''
  const incidents = (snap?.incidents ?? []).filter((i) => i.owner_cell === regional || i.owner_cell === role.cell)
  const assets = new Set(incidents.flatMap((i) => i.asset_ids))
  const cards = incidents.map((i) => fieldCard(i, now)).filter((c) => c !== null)
  const late = (snap?.alerts ?? []).filter((a) => a.kind === 'late_notification' && [...assets].some((x) => a.what_changed.startsWith(x)))
  const mine = (snap?.alerts ?? []).filter((a) => a.who_should_act === role.cell).slice(0, 3)

  return (
    <div className="view phone">
      <TopBar scenarios={scenarios} scenario={scenario} onScenario={setScenario} at={snap?.at ?? at}
        channels={snap?.channels ?? {}} role={role} />
      <main className="view-body">
        {mock && <p className="banner mock">Mock data – this view is not connected to the API yet.</p>}
        {offlineAt && <p className="banner offline">Offline – showing {hhmm(offlineAt)}</p>}
        {error && <p className="banner" role="alert">{error}</p>}
        {problem && <p className="banner" role="alert">{problem}</p>}
        {cards.map((c) => (
          <article key={c.text} className="card done phone-card">
            <h3>{c.text}</h3>
            <p className="dim">Since {hhmm(c.when)}</p>
            <div className="chips">
              {c.ids.slice(0, 2).map((id) => <SourceChip key={id} messageId={id} onOpen={() => setPanel(c.ids)} />)}
            </div>
          </article>
        ))}
        {incidents.length === 0 ? (
          <p className="empty">Nothing here.</p>
        ) : (
          incidents.map((inc) => (
            <section key={inc.id} className="panel phone-stage">
              <h2 className="section-title">Stage · {inc.asset_ids[0]}</h2>
              <IncidentStatus inc={inc} at={now} />
              <Stages inc={inc} at={now} onDone={(id) => step('confirm_step', `${inc.id}:${id}`)} />
              <EtaForm onSet={(eta) => step('set_eta', inc.id, { eta })} />
              {late.filter((a) => a.what_changed.startsWith(inc.asset_ids[0])).map((a) => (
                <p key={a.id} className="stage-late">
                  {a.title.split(' still waiting')[0]} waiting {duration(minutesBetween(a.created_at, now))}
                  <span className="dim"> · {a.title.split(': ').slice(1).join(': ').replace(/\s*\([^)]*\)/g, '')}</span>
                </p>
              ))}
            </section>
          ))
        )}
        {snap && <OpenIncident scenario={scenario} role={role} at={snap.at} onDone={refresh} onError={setProblem} />}
        {mine.map((a) => <AlertCard key={a.id} alert={a} compact onOpenSource={setPanel} onAct={act} onEdit={setEditing} />)}
      </main>
      {panel && <MessagePanel ids={panel} title="Sources" onClose={() => setPanel(null)} />}
      {editing?.draft && (
        <EditDraftDialog draft={editing.draft} onCancel={() => setEditing(null)} onSave={(text) => {
          act(editing, 'edit_draft', text)
          setEditing(null)
        }} />
      )}
    </div>
  )
}
