// Asset table (productContext.md -> Duvar -> Tablo): one row per asset; status first, other facts beside it.
import { useEffect, useRef } from 'react'
import { freshnessText, hhmm, LABEL, SCORE, statusColor, statusText } from '../api/format.ts'
import type { AssetState } from '../api/types.ts'
import StatusDot from './StatusDot.tsx'

type Props = {
  assets: AssetState[]
  names: Record<string, string>
  at: string
  selected: string | null
  /** set when the asset was picked on the map: scroll its row to the middle and highlight it briefly */
  focus?: { id: string | null; n: number }
  onSelect: (assetId: string) => void
}

export default function AssetTable({ assets, names, at, selected, focus, onSelect }: Props) {
  const rows = new Map<string, AssetState[]>()
  for (const a of assets) rows.set(a.asset_id, [...(rows.get(a.asset_id) ?? []), a])
  const selectedRef = useRef<HTMLTableRowElement | null>(null)
  useEffect(() => {
    // block body: scrollIntoView may return a Promise, which React would take for a clean-up function
    selectedRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected])
  useEffect(() => {
    const row = selectedRef.current
    if (!focus?.id || !row) return
    row.scrollIntoView({ block: 'center', behavior: 'smooth' })
    row.classList.remove('flash')
    void row.offsetWidth // restart the animation when the same row is picked again
    row.classList.add('flash')
  }, [focus])

  if (rows.size === 0) return <p className="empty">No assets reported yet.</p>
  return (
    <table className="table">
      <thead>
        <tr>
          <th>Asset</th>
          <th>Status</th>
          <th>Since</th>
          <th>Label</th>
          <th>Score</th>
          <th>Freshness</th>
          <th>Sources</th>
        </tr>
      </thead>
      <tbody>
        {[...rows.entries()].map(([id, facts]) => {
          const main = facts.find((f) => f.attribute === 'status') ?? facts[0]
          const others = facts.filter((f) => f !== main)
          const sources = new Set(facts.flatMap((f) => f.supporting_claim_ids)).size
          const isSel = id === selected
          return (
            <tr
              key={id}
              ref={isSel ? selectedRef : undefined}
              className={`row ${isSel ? 'selected' : ''}`}
              tabIndex={0}
              onClick={() => onSelect(id)}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(id)}
              aria-selected={isSel}
            >
              <td title={names[id] ?? id}>{id.replace(/^(system|area):/, '')}</td>
              <td>
                {main.attribute === 'status' ? (
                  <StatusDot color={statusColor(main.value)} label={statusText(main.value)} />
                ) : (
                  `${main.attribute.replace(/_/g, ' ')}: ${main.value}`
                )}
                {others.map((o) => (
                  <span key={o.attribute} className="sub">
                    {o.attribute.replace(/_/g, ' ')}: {o.value}
                  </span>
                ))}
              </td>
              <td>{hhmm(main.last_confirmed_at ?? main.as_of)}</td>
              <td>{LABEL[main.kind]}</td>
              <td title={main.score_reasons.join('\n')}>{SCORE[main.score]}</td>
              <td>{freshnessText(main.freshness, main.last_confirmed_at, at)}</td>
              <td>{sources}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
