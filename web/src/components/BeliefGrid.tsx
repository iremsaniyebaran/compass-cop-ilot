// Who knows what (feature 18, uiSystem.md -> Kim ne biliyor ızgarası): one 24 px square per cell × critical
// fact: grey = needs to know and does not, amber = holds an older value, green = holds the confirmed value.
// No letters in the squares; the tooltip says cell, value, level and source. Click: the level and its sources.
import type { Belief } from '../api/types.ts'

const LEVELS = ['unaware', 'told', 'seen', 'confirmed', 'common (briefing)'] as const

type Props = {
  beliefs: Belief[]
  names: Record<string, string>
  highlight?: string
  approved?: Set<string>          // gap ids "cell|asset|attribute" closed by an approved message
  onOpen: (ids: string[], title: string) => void
}

const colour = (b: Belief) => (b.current ? 'green' : b.level === 0 ? 'grey' : 'amber')
const pretty = (s: string) => s.replace(/^(system|area):/, '').replace(/_/g, ' ')

export default function BeliefGrid({ beliefs, names, highlight, approved = new Set(), onOpen }: Props) {
  const facts = [...new Map(beliefs.map((b) => [`${b.asset_id}|${b.attribute}`, b])).values()]
  const cells = [...new Set(beliefs.map((b) => b.cell))].sort((a, b) => Number(b === highlight) - Number(a === highlight) || a.localeCompare(b))
  const at = new Map(beliefs.map((b) => [`${b.cell}|${b.asset_id}|${b.attribute}`, b]))
  if (facts.length === 0) return <p className="empty">Nothing has changed yet: everyone works from the same picture.</p>
  return (
    <div className="bg-wrap">
      <table className="bg-table">
        <thead>
          <tr>
            <th scope="col">Cell</th>
            {facts.map((f) => (
              <th key={`${f.asset_id}|${f.attribute}`} scope="col" title={names[f.asset_id] ?? f.asset_id}>
                {pretty(f.asset_id)}
                <span className="dim"> {pretty(f.attribute)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cells.map((cell) => (
            <tr key={cell} className={cell === highlight ? 'mine' : undefined}>
              <th scope="row">{cell}</th>
              {facts.map((f) => {
                const key = `${cell}|${f.asset_id}|${f.attribute}`
                const b = at.get(key)
                if (!b) return <td key={key} className="bg-na" aria-label="not concerned" />
                const ok = approved.has(key) && !b.current
                const label = `${cell} · ${pretty(f.asset_id)} ${pretty(f.attribute)}: ${b.value || 'nothing'} · ${LEVELS[b.level]}${ok ? ' · message approved, not sent by the system' : ''}`
                return (
                  <td key={key}>
                    <button
                      type="button"
                      className={`bg-square ${colour(b)} ${ok ? 'approved' : ''}`}
                      title={label}
                      aria-label={label}
                      onClick={() => onOpen(b.evidence_message_ids, `${cell} · ${LEVELS[b.level]} · ${b.value || 'nothing yet'}`)}
                    />
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="bg-legend dim">
        <span className="bg-square grey" aria-hidden="true" /> needs to know, doesn't
        <span className="bg-square amber" aria-hidden="true" /> old value
        <span className="bg-square green" aria-hidden="true" /> current value
      </p>
    </div>
  )
}
