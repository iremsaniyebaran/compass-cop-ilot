// One section of 'I just walked in' (feature 13): lines with time, text, owner and their sources.
import { hhmm } from '../api/format.ts'
import type { CatchUpLine } from '../api/types.ts'
import SourceChip from './SourceChip.tsx'

const TAG: Record<string, string> = { red: 'ACT', amber: 'CHECK' }

type Props = {
  title: string
  lines: CatchUpLine[]
  onOpen: (ids: string[], title: string) => void
  className?: string
}

export default function CatchUpSection({ title, lines, onOpen, className = '' }: Props) {
  return (
    <section className={`panel cu-section ${className}`} aria-label={title}>
      <h2 className="section-title">{title}</h2>
      {lines.length === 0 ? (
        <p className="empty">Nothing here.</p>
      ) : (
        <ul className="cu-lines">
          {lines.map((l, i) => (
            <li key={`${l.text}-${i}`} className={`cu-line ${l.flag === 'red' || l.flag === 'amber' ? l.flag : ''}`}>
              {l.flag && (
                <span className={`cu-flag ${l.flag === 'red' || l.flag === 'amber' ? l.flag : 'note'}`}>
                  {TAG[l.flag] ?? l.flag}
                </span>
              )}
              {l.at && <span className="mono dim cu-time">{hhmm(l.at)}</span>}
              <span className="cu-text">{l.text}</span>
              {l.owner && (
                <span className="cu-owner mono" title="Who should act">
                  {l.owner}
                </span>
              )}
              <span className="chips cu-sources">
                {l.message_ids.slice(0, 1).map((id) => (
                  <SourceChip key={id} messageId={id} onOpen={() => onOpen(l.message_ids, 'Sources')} />
                ))}
                {l.message_ids.length > 1 && (
                  <button type="button" className="chip" onClick={() => onOpen(l.message_ids, 'Sources')}>
                    +{l.message_ids.length - 1}
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
