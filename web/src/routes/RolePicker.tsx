// "Who are you?" / (feature 15, productContext.md -> Who are you?). No login: the role lives in this browser,
// but the server checks it and signs it into an HttpOnly cookie (docs/security.md S0.1). If COPILOT_ADMIN_PIN is
// set, crisis management also needs the PIN. With the API down the role is kept for offline viewing only.
// With the organisation sign-in on (COPILOT_AUTH=oidc, docs/security.md S1.1) nobody picks a role: one button
// goes to the identity provider, and the role comes back from the server.
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError, authMode, currentSession, signIn } from '../api/client.ts'
import { CELLS, FIELD_TEAMS, home, readRole, saveRole } from '../api/session.ts'
import type { Role } from '../api/types.ts'
import StatusDot from '../components/StatusDot.tsx'
import ThemeSwitch from '../components/ThemeSwitch.tsx'
import '../styles/wall.css'
import '../styles/roles.css'

const NEXT = 'copilot.next'
const SIGNIN_ERRORS: Record<string, string> = {
  oidc_no_mfa: 'Sign in again with multi-factor authentication.',
  oidc_no_role: 'Your account has no COP-ilot role. Ask crisis management.',
  oidc_state: 'This sign-in link expired. Start the sign-in again.',
  oidc_not_configured: 'Sign-in is not set up on this server. Ask the administrator.',
}

/** Where to go after "Who are you?": a path on this site only (no //host, no scheme). */
function safeNext(raw: string | null): string | null {
  return raw && raw.startsWith('/') && !raw.startsWith('//') && !raw.startsWith('/\\') ? raw : null
}

const LEVELS: { level: Role['level']; title: string; sub: string }[] = [
  { level: 3, title: 'Crisis management', sub: 'Whole picture, approve outgoing messages' },
  { level: 2, title: 'Cell', sub: "Your cell's alerts and drafts" },
  { level: 1, title: 'Field', sub: 'Only your assets and tasks' },
]

export default function RolePicker() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const signin = params.get('signin')
  const current = readRole()
  const [level, setLevel] = useState<Role['level'] | null>(current?.level ?? null)
  const [cell, setCell] = useState(current?.level === 2 ? current.cell : '')
  // only a known field team: a free-text name matched no incidents and left the phone empty without a word
  const [team, setTeam] = useState(current?.level === 1 && current.cell in FIELD_TEAMS ? current.cell : '')
  const [name, setName] = useState(current?.name ?? '')
  const [api, setApi] = useState<'checking' | 'ok' | 'down'>('checking')
  const [pin, setPin] = useState('')
  const [pinNeeded, setPinNeeded] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState<'demo' | 'oidc'>('demo')

  useEffect(() => {
    fetch('/api/health').then(
      (r) => setApi(r.ok ? 'ok' : 'down'),
      () => setApi('down'),
    )
    authMode().then(
      (m) => setMode(m.mode),
      () => undefined,
    )
  }, [])

  // back from the organisation sign-in: the server has signed the role from the person's groups
  useEffect(() => {
    if (signin !== 'ok') return
    currentSession().then(
      (role) => {
        saveRole(role)
        const after = safeNext(sessionStorage.getItem(NEXT))
        sessionStorage.removeItem(NEXT)
        navigate(after ?? home(role), { replace: true })
      },
      (e: Error) => setError(e.message),
    )
  }, [signin, navigate])

  const signinError = signin && signin !== 'ok' ? (SIGNIN_ERRORS[signin] ?? 'The sign-in did not work. Try again.') : ''
  const shown = error || signinError

  const organisationSignIn = () => {
    if (next) sessionStorage.setItem(NEXT, next)
    window.location.assign('/api/auth/login')
  }

  const where = level === 3 ? 'Main crisis room' : level === 2 ? cell : team
  const ready = level !== null && where && name.trim() && !busy

  const go = async () => {
    if (!ready || level === null) return
    const role: Role = { level, cell: where, name: name.trim() }
    setBusy(true)
    setError('')
    try {
      await signIn(role, level === 3 ? pin : undefined)
    } catch (e) {
      const code = e instanceof ApiError ? e.code : 'offline'
      if (code !== 'offline') {
        // pin_required, bad_pin, bad_role: the server's words, as they are
        setPinNeeded(pinNeeded || code === 'pin_required' || code === 'bad_pin')
        setError(e instanceof Error ? e.message : '')
        setBusy(false)
        return
      }
      // the API is down: the role still opens the last picture this device saw (writes will ask again)
    }
    setBusy(false)
    saveRole(role)
    navigate(next ?? home(role))
  }

  if (mode === 'oidc') {
    return (
      <main className="roles">
        <h1 className="roles-title">Who are you?</h1>
        <p className="dim">Sign in with your organisation account. Your role comes from your groups.</p>
        {shown && (
          <p className="roles-error" role="alert">
            {shown}
          </p>
        )}
        <button type="button" className="btn primary roles-go" onClick={organisationSignIn}>
          Sign in
        </button>
      </main>
    )
  }

  return (
    <main className="roles">
      <h1 className="roles-title">Who are you?</h1>
      <p className="dim">Pick your role. You can switch any time.</p>
      <div className="roles-levels" role="radiogroup" aria-label="Role">
        {LEVELS.map((l) => (
          <button
            key={l.level}
            type="button"
            role="radio"
            aria-checked={level === l.level}
            aria-label={`${l.title}: ${l.sub}`}
            className={`roles-level ${level === l.level ? 'on' : ''}`}
            onClick={() => setLevel(l.level)}
          >
            <strong>{l.title}</strong>
            <span className="dim">{l.sub}</span>
          </button>
        ))}
      </div>
      {level === 2 && (
        <label className="field">
          <span className="dim">Your cell</span>
          <select value={cell} onChange={(e) => setCell(e.target.value)}>
            <option value="">—</option>
            {CELLS.filter((c) => c !== 'Main crisis room').map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
      )}
      {level === 1 && (
        <label className="field">
          <span className="dim">Your team</span>
          <select value={team} onChange={(e) => setTeam(e.target.value)}>
            <option value="">—</option>
            {Object.entries(FIELD_TEAMS).map(([t, region]) => (
              <option key={t} value={t}>
                {t} ({region})
              </option>
            ))}
          </select>
        </label>
      )}
      <label className="field">
        <span className="dim">Your name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
      </label>
      {level === 3 && pinNeeded && (
        <label className="field">
          <span className="dim">Crisis management PIN</span>
          <input
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            type="password"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={32}
          />
        </label>
      )}
      {error && (
        <p className="roles-error" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="btn primary roles-go" disabled={!ready} onClick={() => void go()}>
        Continue
      </button>
      <nav className="roles-links">
        <Link to="/catchup">I just walked in →</Link>
        <Link to="/scorecard">Scorecard →</Link>
        <Link to="/report">Management report →</Link>
        <Link to="/overview">Overview →</Link>
        <ThemeSwitch />
      </nav>
      <p className="roles-api mono" role="status">
        <StatusDot
          color={api === 'ok' ? 'green' : api === 'down' ? 'red' : 'grey'}
          label={api === 'ok' ? 'API: ok' : api === 'down' ? "API: Can't reach the COP-ilot server." : 'API: checking…'}
        />
      </p>
    </main>
  )
}
