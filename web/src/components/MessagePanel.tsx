// Source panel: the messages behind a card or a table row, as they were written.
import { chip } from '../api/format.ts'
import { useMessage } from '../api/source.tsx'

function One({ id }: { id: string }) {
  const m = useMessage(id)
  if (m === 'missing') return <p className="empty">Source message not found.</p>
  if (!m) return <div className="skeleton" style={{ minHeight: 60 }} />
  return (
    <article className="msg">
      <span className="mono dim" style={{ fontSize: 'var(--fs-xs)' }}>
        {chip(m.sent_at, m.channel, m.sender_cell)}
      </span>
      <strong style={{ fontSize: 'var(--fs-s)' }}>
        {m.sender}
        {m.sender_role ? `, ${m.sender_role}` : ''}
        {m.outbound ? ' · sent outside Elia' : ''}
      </strong>
      <p className="text" lang={m.lang ?? undefined} style={{ margin: 0 }}>
        {m.text}
      </p>
    </article>
  )
}

type Props = { ids: string[]; title: string; onClose: () => void }

export default function MessagePanel({ ids, title, onClose }: Props) {
  return (
    <aside className="drawer" aria-label="Source messages">
      <header>
        <h2 className="section-title" style={{ margin: 0 }}>
          {title}
        </h2>
        <button type="button" className="btn small" onClick={onClose}>
          Close
        </button>
      </header>
      {ids.length === 0 ? <p className="empty">No source messages.</p> : ids.map((id) => <One key={id} id={id} />)}
    </aside>
  )
}
