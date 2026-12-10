// The real data source: the COP-ilot API through the Vite proxy (/api, /ws). productContext.md -> API.
// Errors follow the contract {"error","message"}; the message is shown as it is.
import type { AlignPlan, CatchUp, CheckpointType, DataSource, Scorecard, Draft, DraftAction, GeoJson, LiveMessage, Message, Role, ScenarioInfo, Snapshot } from './types.ts'

const OFFLINE = "Can't reach the COP-ilot server."

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new Error(OFFLINE)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error((body && typeof body.message === 'string' && body.message) || OFFLINE)
  return body as T
}

const post = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

/** Message ids carry '#' and '/' (S1/teams/General#34): encode each part, keep the slashes. */
const messagePath = (id: string) => `/api/messages/${id.split('/').map(encodeURIComponent).join('/')}`

export const apiSource: DataSource = {
  async scenarios() {
    // offline (feature 15): the scenario list this device saw last, so the last picture can still open
    try {
      const list = await call<ScenarioInfo[]>('/api/scenarios')
      localStorage.setItem('copilot.scenarios', JSON.stringify(list))
      return list
    } catch (e) {
      const saved = localStorage.getItem('copilot.scenarios')
      if (saved) return JSON.parse(saved) as ScenarioInfo[]
      throw e
    }
  },
  snapshot: (scenario, at) =>
    call<Snapshot>(`/api/snapshot?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  message: (id) => call<Message>(messagePath(id)),
  geo: (scenario) => call<GeoJson>(`/api/geo?${new URLSearchParams({ scenario })}`),
  grid: () => call<GeoJson>('/api/grid'),
  async act(scenario: string, kind: DraftAction, draft: Draft, role: Role, at: string, text?: string) {
    await call('/api/actions', post({ scenario, kind, target_id: draft.id, actor: role, payload: text ? { text } : {}, at }))
  },
  async incidentAction(scenario, kind, target, role, at, payload) {
    await call('/api/actions', post({ scenario, kind, target_id: target, actor: role, payload: payload ?? {}, at }))
  },
  checkpointTypes: () => call<CheckpointType[]>('/api/checkpoints'),
  replay(scenario, from, speed, onSnapshot, onEnd) {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const q = new URLSearchParams({ scenario, speed: String(speed), from })
    const ws = new WebSocket(`${proto}://${location.host}/ws/replay?${q}`)
    let stopped = false
    ws.onmessage = (ev) => {
      const data = JSON.parse(String(ev.data))
      if (data && typeof data.error === 'string') onEnd(data.message ?? OFFLINE)
      else onSnapshot(data as Snapshot)
    }
    ws.onerror = () => !stopped && onEnd(OFFLINE)
    ws.onclose = () => !stopped && onEnd()
    return () => {
      stopped = true
      ws.close()
    }
  },
  scorecard: () => call<Scorecard>('/api/scorecard'),
  align: (scenario, at) => call<AlignPlan>(`/api/align?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  catchup: (scenario, at) =>
    call<CatchUp>(`/api/catchup?${new URLSearchParams({ scenario, ...(at ? { at } : {}) })}`),
  live: (scenario: string, msg: LiveMessage) => call<Message>('/api/messages/live', post({ scenario, ...msg })),
}
