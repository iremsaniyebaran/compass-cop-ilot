import { useEffect, useState } from 'react'
import StatusDot, { type StatusColor } from './components/StatusDot.tsx'

// Feature 01 skeleton: proves web -> Vite proxy -> FastAPI works. Real screens come in 10, 13, 14, 15.
type ApiState = 'checking' | 'ok' | 'down'

const VIEW: Record<ApiState, { color: StatusColor; label: string }> = {
  checking: { color: 'grey', label: 'API: checking…' },
  ok: { color: 'green', label: 'API: ok' },
  down: { color: 'red', label: "API: Can't reach the COP-ilot server." },
}

export default function App() {
  const [api, setApi] = useState<ApiState>('checking')

  useEffect(() => {
    const ctrl = new AbortController()
    fetch('/api/health', { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((body: { status?: string }) => setApi(body.status === 'ok' ? 'ok' : 'down'))
      .catch((e: unknown) => {
        if (!(e instanceof DOMException && e.name === 'AbortError')) setApi('down')
      })
    return () => ctrl.abort()
  }, [])

  const v = VIEW[api]
  return (
    <main
      style={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        padding: 'var(--sp-4)',
        boxSizing: 'border-box',
      }}
    >
      <section
        style={{
          background: 'var(--surface)',
          border: '1px solid var(--line)',
          borderRadius: 'var(--radius)',
          padding: 'var(--sp-6)',
          display: 'grid',
          gap: 'var(--sp-3)',
        }}
      >
        <h1 style={{ fontSize: 'var(--fs-xl)', fontWeight: 600, margin: 0 }}>COP-ilot is running</h1>
        <p role="status" aria-live="polite" style={{ fontFamily: 'var(--mono)', fontSize: 'var(--fs-s)', margin: 0 }}>
          <StatusDot color={v.color} label={v.label} />
        </p>
      </section>
    </main>
  )
}
