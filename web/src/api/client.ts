// The real data source: the COP-ilot API through the Vite proxy (/api, /ws). productContext.md -> API.
// Errors follow the contract {"error","message"}; the message is shown as it is.
import type { AlignPlan, CatchUp, CheckpointType, DataSource, Draft, DraftAction, GeoJson, LiveMessage, Message, Report, Role, ScenarioInfo, Scorecard, Snapshot } from './types.ts'
import { readRole } from './session.ts'
import { createPasskey, signWithPasskey } from './passkey.ts'

export const OFFLINE = "Can't reach the COP-ilot server."

/** An API error with its contract code (no_session, pin_required, forbidden, ...). */
export class ApiError extends Error {
  code: string
  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, { credentials: 'same-origin', ...init })
  } catch {
    throw new ApiError('offline', OFFLINE)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const code = body && typeof body.error === 'string' ? body.error : 'offline'
    throw new ApiError(code, (body && typeof body.message === 'string' && body.message) || OFFLINE)
  }
  return body as T
}

/** "Who are you?": the server checks the role and signs it into an HttpOnly cookie (docs/security.md S0.1). */
export const signIn = (role: Role, pin?: string) =>
  call<Role>('/api/session', post({ ...role, ...(pin ? { pin } : {}) }))

/** The role the server signed (after the organisation sign-in, S1.1); 401 without a session. */
export const currentSession = () => call<Role>('/api/session')

/** 'demo': pick a role. 'oidc': the organisation's sign-in at /api/auth/login (docs/security.md S1.1). */
export const authMode = () => call<{ mode: 'demo' | 'oidc' }>('/api/auth/mode')

/** Every read and write needs the signed session (S1.2). If it ended (API restart), sign in again once with the
 *  saved role; a crisis-management role behind a PIN, or the organisation sign-in, is not re-signed silently:
 *  the person signs in again. */
async function withSession<T>(write: () => Promise<T>, role: Role | null): Promise<T> {
  try {
    return await write()
  } catch (e) {
    if (!(e instanceof ApiError) || e.code !== 'no_session' || !role) throw e
    await signIn(role)
    return write()
  }
}

/** An action the server wants signed (COPILOT_SIGNED_APPROVALS, docs/security.md S2.1): make a passkey on this
 *  device if the person has none, then sign exactly this action and send it again with the signature. */
async function action(body: Record<string, unknown>): Promise<unknown> {
  try {
    return await call('/api/actions', post(body))
  } catch (e) {
    if (!(e instanceof ApiError) || e.code !== 'signature_required') throw e
  }
  const info = await call<{ registered: number }>('/api/passkeys')
  if (info.registered === 0) {
    const reg = await call<{ options: Record<string, unknown> }>('/api/passkeys/register/options', post({}))
    await call('/api/passkeys/register', post({ credential: await createPasskey(reg.options) }))
  }
  const sign = await call<{ options: Record<string, unknown> }>('/api/actions/sign-options', post(body))
  return call('/api/actions', post({ ...body, signature: await signWithPasskey(sign.options) }))
}

function post(body: unknown): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

const read = <T,>(path: string) => withSession(() => call<T>(path), readRole())

/** Message ids carry '#' and '/' (S1/teams/General#34): encode each part, keep the slashes. */
const messagePath = (id: string) => `/api/messages/${id.split('/').map(encodeURIComponent).join('/')}`

export const apiSource: DataSource = {
  async scenarios() {
    // offline (feature 15): the scenario list this device saw last, so the last picture can still open
    try {
      const list = await read<ScenarioInfo[]>('/api/scenarios')
      localStorage.setItem('copilot.scenarios', JSON.stringify(list))
      return list
    } catch (e) {
      const saved = localStorage.getItem('copilot.scenarios')
      if (saved) return JSON.parse(saved) as ScenarioInfo[]
      throw e
    }
  },
  snapshot: (scenario, at) =>
    read<Snapshot>(`/api/snapshot?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  message: (id) => read<Message>(messagePath(id)),
  geo: (scenario) => read<GeoJson>(`/api/geo?${new URLSearchParams({ scenario })}`),
  grid: () => read<GeoJson>('/api/grid'),
  async act(scenario: string, kind: DraftAction, draft: Draft, role: Role, at: string, text?: string) {
    await withSession(() => action({ scenario, kind, target_id: draft.id, payload: text ? { text } : {}, at }), role)
  },
  async incidentAction(scenario, kind, target, role, at, payload) {
    await withSession(() => action({ scenario, kind, target_id: target, payload: payload ?? {}, at }), role)
  },
  checkpointTypes: () => read<CheckpointType[]>('/api/checkpoints'),
  replay(scenario, from, speed, onSnapshot, onEnd) {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const q = new URLSearchParams({ scenario, speed: String(speed), from })
    let ws: WebSocket
    let stopped = false
    let renewing = false
    // the session cookie goes with the WebSocket too (S1.2); if it ended, sign in again once and reconnect
    const open = (retry: boolean) => {
      const sock = new WebSocket(`${proto}://${location.host}/ws/replay?${q}`)
      ws = sock
      const live = () => sock === ws && !stopped
      sock.onmessage = (ev) => {
        const data = JSON.parse(String(ev.data))
        if (data && typeof data.error === 'string') {
          const role = readRole()
          if (data.error === 'no_session' && retry && role) {
            renewing = true
            signIn(role).then(
              () => {
                renewing = false
                if (!stopped) open(false)
              },
              () => {
                renewing = false
                if (!stopped) onEnd(data.message ?? OFFLINE)
              },
            )
          } else onEnd(data.message ?? OFFLINE)
        } else onSnapshot(data as Snapshot)
      }
      sock.onerror = () => live() && !renewing && onEnd(OFFLINE)
      sock.onclose = () => live() && !renewing && onEnd()
    }
    open(true)
    return () => {
      stopped = true
      ws.close()
    }
  },
  scorecard: () => read<Scorecard>('/api/scorecard'),
  align: (scenario, at) => read<AlignPlan>(`/api/align?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  catchup: (scenario, at) =>
    read<CatchUp>(`/api/catchup?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  report: (scenario, at) =>
    read<Report>(`/api/report?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  live: (scenario: string, msg: LiveMessage) =>
    withSession(() => call<Message>('/api/messages/live', post({ scenario, ...msg })), readRole()),
}
