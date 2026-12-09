// Edit dialog (uiSystem.md -> Dialog): edit the draft text, then "Save and approve" or "Cancel".
import { useState } from 'react'
import type { Draft } from '../api/types.ts'

type Props = { draft: Draft; onSave: (text: string) => void; onCancel: () => void }

export default function EditDraftDialog({ draft, onSave, onCancel }: Props) {
  const [text, setText] = useState(draft.text)
  return (
    <div className="backdrop" role="dialog" aria-modal="true" aria-label={`Edit draft to ${draft.to}`}>
      <div className="dialog">
        <h2 className="section-title" style={{ margin: 0 }}>
          Draft to {draft.to}
        </h2>
        <textarea value={text} onChange={(e) => setText(e.target.value)} autoFocus lang={draft.lang} />
        <div className="actions">
          <button type="button" className="btn primary" disabled={!text.trim()} onClick={() => onSave(text.trim())}>
            Save and approve
          </button>
          <button type="button" className="btn" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  )
}
