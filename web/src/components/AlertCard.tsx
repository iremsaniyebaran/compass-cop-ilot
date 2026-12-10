// Alert card (productContext.md -> Duvar, uiSystem.md -> AlertCard). Same card everywhere.
// The system never sends: approving only records a person's decision.
import { useState } from 'react'
import { hhmm } from '../api/format.ts'
import type { Alert, DraftAction } from '../api/types.ts'
import SourceChip from './SourceChip.tsx'

type Props = {
  alert: Alert
  compact?: boolean
  onOpenSource: (ids: string[]) => void
  onAct: (alert: Alert, kind: DraftAction, text?: string) => void
  onEdit: (alert: Alert) => void
  /** crisis management confirms a step a field team said is done (kind step_report) */
  onConfirmStep?: (alert: Alert) => void
}

const LANG: Record<string, string> = { nl: 'Dutch', fr: 'French', en: 'English' }

export default function AlertCard({ alert, compact = false, onOpenSource, onAct, onEdit, onConfirmStep }: Props) {
  const [open, setOpen] = useState(!compact)
  const [draftOpen, setDraftOpen] = useState(false)
  const d = alert.draft
  const decided = d && d.status !== 'proposed'
  const tone = decided ? (d.status === 'rejected' ? 'rejected' : 'done') : alert.severity

  if (!open) {
    return (
      <article className={`card compact ${tone}`}>
        <button type="button" className="summary" onClick={() => setOpen(true)} aria-expanded="false">
          <h3>
            <span className={`sev ${alert.severity}`}>{alert.severity === 'red' ? 'ACT' : 'CHECK'}</span>
            {alert.title}
          </h3>
          <p className="dim">{alert.what_changed}</p>
        </button>
      </article>
    )
  }
  return (
    <article className={`card ${tone}`}>
      <h3>
        <span className={`sev ${alert.severity}`}>{alert.severity === 'red' ? 'ACT' : 'CHECK'}</span>
        {alert.title}
      </h3>
      <p>
        <span className="label">What changed: </span>
        {alert.what_changed}
      </p>
      {alert.evidence_message_ids.length > 0 && (
        <div className="chips">
          {alert.evidence_message_ids.slice(0, 4).map((id) => (
            <SourceChip key={id} messageId={id} onOpen={() => onOpenSource(alert.evidence_message_ids)} />
          ))}
        </div>
      )}
      {alert.decision_at_risk && (
        <p>
          <span className="label">Decision at risk: </span>
          {alert.decision_at_risk}
        </p>
      )}
      {alert.who_should_act && (
        <p>
          <span className="label">Who should act: </span>
          <span className="mono">{alert.who_should_act}</span>
        </p>
      )}
      {d && (
        <div className={`draft ${draftOpen ? 'open' : ''}`}>
          <span className="meta">
            Draft to {d.to} · {LANG[d.lang] ?? d.lang}
          </span>
          <span className="text" onClick={() => setDraftOpen(!draftOpen)}>
            {d.text}
          </span>
        </div>
      )}
      {alert.kind === 'step_report' && onConfirmStep && (
        <div className="actions">
          <button type="button" className="btn primary" onClick={() => onConfirmStep(alert)}>
            Confirm step
          </button>
        </div>
      )}
      {d && !decided && (
        <div className="actions">
          <button type="button" className="btn primary" onClick={() => onAct(alert, 'approve_draft')}>
            Approve
          </button>
          <button type="button" className="btn" onClick={() => onEdit(alert)}>
            Edit
          </button>
          <button type="button" className="btn danger" onClick={() => onAct(alert, 'reject_draft')}>
            Reject
          </button>
        </div>
      )}
      {d && decided && d.status !== 'rejected' && (
        <p role="status">
          Approved by {d.approved_by} at {hhmm(d.approved_at)}. Not sent automatically – send it from your usual channel.
        </p>
      )}
      {d && d.status === 'rejected' && (
        <p role="status" className="dim">
          Rejected by {d.approved_by} at {hhmm(d.approved_at)}.
        </p>
      )}
      {compact && (
        <button type="button" className="btn small" onClick={() => setOpen(false)}>
          Collapse
        </button>
      )}
    </article>
  )
}
