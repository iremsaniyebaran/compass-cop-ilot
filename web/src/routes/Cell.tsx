// Cell view /cell/:cellId (feature 15, productContext.md -> Hücre): your alerts · drafts waiting for you ·
// asked by outside parties. It follows the Wall's clock; approving only records a person's decision.
import { useState } from 'react'
import { useParams } from 'react-router'
import { hhmm } from '../api/format.ts'
import { readRole } from '../api/session.ts'
import { useData } from '../api/source.tsx'
import type { Alert, DraftAction, Role } from '../api/types.ts'
import { useScenario } from '../api/useScenario.ts'
import { useSnapshot } from '../api/useSnapshot.ts'
import AlertCard from '../components/AlertCard.tsx'
import BeliefGrid from '../components/BeliefGrid.tsx'
import EditDraftDialog from '../components/EditDraftDialog.tsx'
import MessagePanel from '../components/MessagePanel.tsx'
import SourceChip from '../components/SourceChip.tsx'
import TopBar from '../components/TopBar.tsx'
import '../styles/wall.css'
import '../styles/views.css'

const concerns = (a: Alert, cell: string) => a.who_should_act === cell || a.id.endsWith(`:${cell}`)
const waiting = (a: Alert) => a.draft !== null && a.draft.status === 'proposed'

export default function CellPage({ mock = false }: { mock?: boolean }) {
  const source = useData()
  const cell = decodeURIComponent(useParams().cellId ?? '')
  const role = readRole() as Role
  const { scenarios, scenario, setScenario, at } = useScenario()
  const [tick, setTick] = useState(0)
  const { snap, offlineAt, error } = useSnapshot(scenario, at, tick)
  const [panel, setPanel] = useState<string[] | null>(null)
  const [editing, setEditing] = useState<Alert | null>(null)
  const [failed, setFailed] = useState<string | null>(null)

  const act = (alert: Alert, kind: DraftAction, text?: string) => {
    if (!alert.draft || !snap) return
    source.act(scenario, kind, alert.draft, role, snap.at, text).then(
      () => setTick((n) => n + 1),
      (e: unknown) => setFailed(e instanceof Error ? e.message : 'Your action was not saved. Try again.'),
    )
  }

  const alerts = snap?.alerts ?? []
  const drafts = alerts.filter((a) => waiting(a) && a.who_should_act === cell)
  const mine = alerts.filter((a) => concerns(a, cell) && !drafts.includes(a))
  const asked = (snap?.obligations ?? []).filter((o) => o.owner_cell === cell && !o.answered_at)
  const open = (ids: string[]) => setPanel(ids)

  return (
    <div className="view">
      <TopBar scenarios={scenarios} scenario={scenario} onScenario={setScenario} at={snap?.at ?? at}
        channels={snap?.channels ?? {}} role={role} />
      <main className="view-body">
        {mock && <p className="banner mock">Mock data – this view is not connected to the API yet.</p>}
        {offlineAt && <p className="banner offline">Offline – showing {hhmm(offlineAt)}</p>}
        {(error || failed) && <p className="banner" role="alert">{failed ?? error}</p>}
        <h1 className="view-title">{cell}</h1>
        <section aria-labelledby="your-alerts">
          <h2 id="your-alerts" className="section-title">Your alerts</h2>
          {mine.length === 0 ? <p className="empty">Nothing here.</p> : (
            <div className="view-list">
              {mine.map((a) => <AlertCard key={a.id} alert={a} compact onOpenSource={open} onAct={act} onEdit={setEditing} />)}
            </div>
          )}
        </section>
        <section aria-labelledby="drafts">
          <h2 id="drafts" className="section-title">Drafts waiting for you</h2>
          {drafts.length === 0 ? <p className="empty">Nothing here.</p> : (
            <div className="view-list">
              {drafts.map((a) => <AlertCard key={a.id} alert={a} onOpenSource={open} onAct={act} onEdit={setEditing} />)}
            </div>
          )}
        </section>
        <section aria-labelledby="asked">
          <h2 id="asked" className="section-title">Asked by outside parties</h2>
          {asked.length === 0 ? <p className="empty">Nothing here.</p> : (
            <ul className="view-lines">
              {asked.map((o) => {
                const late = o.due_at !== null && snap !== null && o.due_at <= snap.at
                return (
                  <li key={o.id} className={late ? 'red' : 'amber'}>
                    <span className={`cu-flag ${late ? 'red' : 'amber'}`}>{late ? 'ACT' : 'CHECK'}</span>
                    <span>
                      {o.requester} asked: {o.request}
                      {o.due_at && <span className="dim"> · due {hhmm(o.due_at)}</span>}
                    </span>
                    <SourceChip messageId={o.message_id} onOpen={() => open([o.message_id])} />
                  </li>
                )
              })}
            </ul>
          )}
        </section>
        <section aria-labelledby="who-knows">
          <h2 id="who-knows" className="section-title">Who knows what</h2>
          <div className="panel">
            <BeliefGrid beliefs={snap?.beliefs ?? []} names={{}} highlight={cell} onOpen={(ids) => open(ids)} />
          </div>
        </section>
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
