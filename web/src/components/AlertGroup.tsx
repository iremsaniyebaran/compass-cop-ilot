// Cards about the same step or fact, one per party ("fire still waiting: Line earthed", "police still waiting:
// Line earthed"), shown as one card with the parties named; open it to act per party (each has its own draft).
import { useState } from 'react'
import type { Alert, DraftAction } from '../api/types.ts'
import AlertCard from './AlertCard.tsx'

type Props = {
  alerts: Alert[]
  onOpenSource: (ids: string[]) => void
  onAct: (alert: Alert, kind: DraftAction, text?: string) => void
  onEdit: (alert: Alert) => void
}

const partyOf = (a: Alert) => a.id.slice(a.id.lastIndexOf(':') + 1)
const escape = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

export default function AlertGroup({ alerts, onOpenSource, onAct, onEdit }: Props) {
  const [open, setOpen] = useState(false)
  const first = alerts[0]
  const parties = alerts.map(partyOf)
  const rest = first.title.startsWith(partyOf(first)) ? first.title.slice(partyOf(first).length) : `: ${first.title}`
  const title = `${parties.join(', ')}${rest.replace(/^ is /, ' are ')}`
  const red = alerts.some((a) => a.severity === 'red')
  return (
    <article className={`card compact ${red ? 'red' : 'amber'} alert-group`}>
      <button type="button" className="summary" aria-expanded={open} onClick={() => setOpen(!open)}>
        <h3>
          <span className={`sev ${red ? 'red' : 'amber'}`}>{red ? 'ACT' : 'CHECK'}</span>
          {title}
        </h3>
        <span className="dim alert-group-sub">
          {first.what_changed.replace(new RegExp(`;?\\s*${escape(partyOf(first))} [^;]*$`), '')} · {alerts.length} parties
          {open ? '' : ' · open to act per party'}
        </span>
      </button>
      {open && (
        <div className="alert-group-items">
          {alerts.map((a) => (
            <AlertCard key={a.id} alert={a} compact onOpenSource={onOpenSource} onAct={onAct} onEdit={onEdit} />
          ))}
        </div>
      )}
    </article>
  )
}
