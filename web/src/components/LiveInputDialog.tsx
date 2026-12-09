// Live input (productContext.md -> replay bar "Live input"): type a message as if it came in now.
// It is stored and read like any other message; nothing is sent anywhere.
import { useState } from 'react'
import type { LiveMessage } from '../api/types.ts'

type Props = { at: string; onSave: (msg: LiveMessage) => void; onCancel: () => void }

const CELLS = ['', 'Main crisis room', 'CCC', 'CCI', 'CCP', 'CCNO', 'CC-Sud', 'NCC']

export default function LiveInputDialog({ at, onSave, onCancel }: Props) {
  const [sender, setSender] = useState('')
  const [cell, setCell] = useState('')
  const [text, setText] = useState('')
  const ok = sender.trim() && text.trim()
  return (
    <div className="backdrop" role="dialog" aria-modal="true" aria-label="Live input">
      <div className="dialog">
        <h2 className="section-title" style={{ margin: 0 }}>
          Live input
        </h2>
        <label className="field">
          <span className="dim">Your name</span>
          <input value={sender} onChange={(e) => setSender(e.target.value)} autoFocus />
        </label>
        <label className="field">
          <span className="dim">Cell (empty: outside Elia)</span>
          <select value={cell} onChange={(e) => setCell(e.target.value)}>
            {CELLS.map((c) => (
              <option key={c} value={c}>
                {c || '—'}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="dim">Message</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <div className="actions">
          <button
            type="button"
            className="btn primary"
            disabled={!ok}
            onClick={() => onSave({ sender: sender.trim(), sender_cell: cell || null, text: text.trim(), at })}
          >
            Add message
          </button>
          <button type="button" className="btn" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  )
}
