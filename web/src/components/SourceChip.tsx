// Source chip (uiSystem.md -> SourceChip): '16:57 · Teams · CCI'. Click opens the source message.
import { chip } from '../api/format.ts'
import { useMessage } from '../api/source.tsx'

type Props = { messageId: string; onOpen: (id: string) => void }

export default function SourceChip({ messageId, onOpen }: Props) {
  const m = useMessage(messageId)
  const label = m && m !== 'missing' ? chip(m.sent_at, m.channel, m.sender_cell ?? m.sender) : m === 'missing' ? 'source' : '…'
  return (
    <button type="button" className="chip" onClick={() => onOpen(messageId)} title="Open source message">
      {label}
    </button>
  )
}
