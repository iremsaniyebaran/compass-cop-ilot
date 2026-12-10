// Fewest messages (feature 19): "{gaps} gaps, {n} messages"; each message is a draft in its readers' language.
// Approving records a person's decision; nothing is sent automatically.
import { useState } from 'react'
import { hhmm } from '../api/format.ts'
import type { AlignMessage, AlignPlan } from '../api/types.ts'

type Props = {
  plan: AlignPlan
  onAct: (m: AlignMessage, kind: 'approve_draft' | 'reject_draft') => void
  onEdit: (m: AlignMessage) => void
}

const LANG: Record<string, string> = { nl: 'Dutch', fr: 'French', en: 'English' }

export default function AlignPanel({ plan, onAct, onEdit }: Props) {
  const [open, setOpen] = useState(false)
  if (plan.gaps === 0) return null
  return (
    <section className="card align-panel" aria-label="Fewest messages">
      <button type="button" className="summary" aria-expanded={open} onClick={() => setOpen(!open)}>
        <h3>
          <span className="sev amber">PLAN</span>
          Fewest messages: {plan.gaps} gaps, {plan.messages.length} {plan.messages.length === 1 ? 'message' : 'messages'}
        </h3>
      </button>
      {open && (
        <ol className="align-list">
          {plan.messages.map((m) => {
            const d = plan.decided[m.id]
            return (
              <li key={m.id} className="draft">
                <span className="meta">
                  From {m.from_cell} to {m.to} · {LANG[m.lang] ?? m.lang} · closes {m.closes_gaps.length}{' '}
                  {m.closes_gaps.length === 1 ? 'gap' : 'gaps'}
                </span>
                <span className="text">{m.draft_text}</span>
                {!d ? (
                  <div className="actions">
                    <button type="button" className="btn primary small" onClick={() => onAct(m, 'approve_draft')}>Approve</button>
                    <button type="button" className="btn small" onClick={() => onEdit(m)}>Edit</button>
                    <button type="button" className="btn small danger" onClick={() => onAct(m, 'reject_draft')}>Reject</button>
                  </div>
                ) : d.status === 'reject_draft' ? (
                  <span className="dim">Rejected by {d.by} at {hhmm(d.at)}.</span>
                ) : (
                  <span role="status">
                    Approved by {d.by} at {hhmm(d.at)}. Not sent automatically – send it from your usual channel.
                  </span>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}
