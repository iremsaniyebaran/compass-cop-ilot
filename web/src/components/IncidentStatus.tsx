// One line per incident, for whoever calls (a customer, the ministry, NCCN): what happened, which stage,
// what comes next, when it should be over and when we last heard. Same line on the Wall and the phone.
import { hhmm } from '../api/format.ts'
import type { Incident } from '../api/types.ts'

function progressOf(inc: Incident, at: string) {
  const passed = new Set(inc.steps.filter((s) => s.passed_at && s.passed_at <= at).map((s) => s.step_id))
  const next = inc.checklist.steps.find((s) => !passed.has(s.id))
  return { done: passed.size, total: inc.checklist.steps.length, next: next?.label ?? null }
}

const clean = (label: string) => label.replace(/\s*\([^)]*\)/g, '')

export default function IncidentStatus({ inc, at, names }: { inc: Incident; at: string; names?: Record<string, string> }) {
  const p = progressOf(inc, at)
  const asset = names?.[inc.asset_ids[0]] ?? inc.asset_ids[0]
  const late = inc.eta && inc.eta < at
  return (
    <div className="incident-status">
      <strong>
        {clean(inc.checklist.label)} · {asset}
      </strong>
      <span>
        {p.done}/{p.total} steps{p.next ? ` · next: ${clean(p.next)}` : ' · all steps done'}
      </span>
      <span className={late ? 'incident-late' : 'dim'}>
        {inc.eta ? `Expected end ${hhmm(inc.eta)}${late ? ' (passed)' : ''} · ${inc.eta_by ?? ''}` : 'No expected end yet'}
      </span>
      {inc.location && (
        <span className="dim">
          Location: {inc.location.source === 'gps' ? `phone ${inc.location.label}` : inc.location.source === 'place' ? `near ${inc.location.label} (from the text)` : inc.location.label}
        </span>
      )}
      <span className="dim mono">
        {inc.owner_cell} · last update {hhmm(inc.updated_at ?? inc.opened_at)}
        {inc.opened_by ? ` · opened by ${inc.opened_by}` : ''}
      </span>
    </div>
  )
}
