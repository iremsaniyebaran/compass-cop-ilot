// TypeScript mirror of core/schema.py (databaseSchema.md -> Snapshot). Change both together.
export type Severity = 'red' | 'amber'
export type ClaimKind = 'confirmed' | 'unconfirmed' | 'question'
export type Score = 'high' | 'medium' | 'low'
export type Freshness = 'current' | 'uncertain' | 'expired'
export type ChannelHealth = 'online' | 'late' | 'down'
export type DraftStatus = 'proposed' | 'approved' | 'edited' | 'rejected'
export type SourceClass = 'elia' | 'authority' | 'partner' | 'world' | 'public'

export type AssetState = {
  asset_id: string
  attribute: string
  value: string
  kind: ClaimKind
  score: Score
  score_reasons: string[]
  freshness: Freshness
  last_confirmed_at: string | null
  last_confirmed_by: string | null
  who_can_confirm: string | null
  supporting_claim_ids: string[]
  conflicting_claim_ids: string[]
  as_of: string
}

export type Draft = {
  id: string
  to: string
  lang: string
  text: string
  based_on_claim_ids: string[]
  status: DraftStatus
  approved_by: string | null
  approved_at: string | null
}

export type Alert = {
  id: string
  kind: string
  severity: Severity
  title: string
  what_changed: string
  decision_at_risk: string | null
  who_should_act: string | null
  draft: Draft | null
  evidence_message_ids: string[]
  created_at: string
  /** 0 life safety, 1 red, 2 amber ("Do now" order; the list arrives sorted) */
  priority?: number
  /** cards about the same step or fact, one per party */
  group?: string | null
}

export type StepState = {
  step_id: string
  passed_at: string | null
  evidence_message_ids: string[]
  confirmed_by: string | null
  notified: Record<string, string>
  /** ticked in the app by a person (field team or cell), not read from a message */
  by_hand?: boolean
  /** a field team said it is done but may not confirm it: waits for crisis management */
  reported_by?: string | null
  reported_at?: string | null
}

export type Incident = {
  id: string
  incident_type: string
  asset_ids: string[]
  opened_at: string
  owner_cell: string
  checklist: { incident_type: string; label: string; steps: { id: string; label: string }[] }
  steps: StepState[]
  opened_by?: string | null
  /** expected end: set in the app, else the latest ETA an Elia cell said */
  eta?: string | null
  eta_by?: string | null
  updated_at?: string | null
  /** where an incident opened in the app is: phone GPS, a known substation or a town named in the text */
  location?: { lon: number; lat: number; source: 'gps' | 'place' | 'asset'; label: string } | null
}

export type CheckpointType = { incident_type: string; label: string; steps: { id: string; label: string }[] }

/** Field and cell actions on incidents (checkpoint library, feature 08 + field input). */
export type IncidentAction = 'confirm_step' | 'set_eta' | 'open_incident'

export type Obligation = {
  id: string
  message_id: string
  requester: string
  source_class: SourceClass
  request: string
  owner_cell: string | null
  due_at: string | null
  opened_at: string
  answered_at: string | null
  answer_message_id: string | null
}

export type Question = {
  id: string
  text: string
  asked_by: string[]
  can_answer: string | null
  asset_id: string | null
  opened_at: string
  closed_at: string | null
}

export type Snapshot = {
  scenario: string
  at: string
  assets: AssetState[]
  alerts: Alert[]
  incidents: Incident[]
  beliefs: Belief[]
  obligations: Obligation[]
  mismatches: unknown[]
  channels: Record<string, ChannelHealth>
  questions: Question[]
  decisions?: Decision[]            // feature 17: decisions at risk (or resolved) at this moment
}

/** Who knows what (feature 18): level 0 unaware, 1 told, 2 seen, 3 confirmed, 4 common. */
export type Belief = {
  cell: string
  asset_id: string
  attribute: string
  value: string
  level: 0 | 1 | 2 | 3 | 4
  evidence_message_ids: string[]
  as_of: string
  current: boolean
  needs_to_know: boolean
}

/** Fewest messages (feature 19). */
export type AlignMessage = {
  id: string
  from_cell: string
  to: string
  lang: string
  claim_ids: string[]
  draft_text: string
  closes_gaps: string[]
  weight: number
}
export type AlignPlan = {
  scenario: string
  at: string
  gaps: number
  messages: AlignMessage[]
  decided: Record<string, { status: string; by: string; at: string }>
}

export type Decision = {
  id: string
  message_id: string
  owner_cell: string
  kind: 'dispatch' | 'external_text' | 'promise' | 'operation'
  summary: string
  depends_on: [string, string, string][]
  external: boolean
  status: 'active' | 'at_risk' | 'resolved'
  at_risk_since: string | null
  resolved_at: string | null
}

export type Message = {
  id: string
  scenario: string
  channel: string
  sent_at: string
  sender: string
  sender_role: string | null
  sender_cell: string | null
  sender_org: string | null
  recipients: string[]
  conversation: string | null
  lang: string | null
  text: string
  outbound: boolean
}

export type CatchUpLine = {
  text: string
  message_ids: string[]
  at: string | null
  owner: string | null
  flag: string | null
}

/** Management report (use case 3): one page, every line with its sources. */
export type ReportLine = { text: string; detail: string | null; tone: 'red' | 'amber' | 'green' | 'info'; evidence_message_ids: string[] }
export type ReportSection = { key: string; title: string; summary: string; lines: ReportLine[] }
export type Report = { scenario: string; at: string; headline: string; sections: ReportSection[] }

export type CatchUp = {
  scenario: string
  as_of: string
  situation: CatchUpLine[]
  turning_points: CatchUpLine[]
  decisions_at_risk: CatchUpLine[]
  still_open: CatchUpLine[]
  said_outside: CatchUpLine[]
}

export type Measure = { id: string; label: string; value: string; detail: string; ok: boolean | null }
export type ScenarioScore = { status: 'not_run' } | { status: 'golden' | 'blind'; as_of: string; measures: Measure[] }
export type Scorecard = Record<string, ScenarioScore>

export type ScenarioInfo = { id: string; label: string; date: string; start: string; end: string }

export type GeoFeature = {
  type: 'Feature'
  geometry: { type: 'Point'; coordinates: [number, number] } | { type: 'LineString'; coordinates: [number, number][] }
  properties: { asset_id: string; name: string | null; kv: number | null; status: string }
}
export type GeoJson = { type: 'FeatureCollection'; features: GeoFeature[] }

export type Role = { level: 1 | 2 | 3; cell: string; name: string }

export type DraftAction = 'approve_draft' | 'edit_draft' | 'reject_draft'

/** Where the Wall gets its data: the mock (until the UI is approved) or the API. */
export interface DataSource {
  scenarios(): Promise<ScenarioInfo[]>
  snapshot(scenario: string, at: string | null): Promise<Snapshot>
  message(id: string): Promise<Message>
  geo(scenario: string): Promise<GeoJson>
  /** The whole network (slim) for the map background; optional (the mock has none). */
  grid?(): Promise<GeoJson>
  act(scenario: string, kind: DraftAction, draft: Draft, role: Role, at: string, text?: string): Promise<void>
  /** Tick a step, give the expected end, or open an incident; target: '<incident id>:<step>', '<incident id>',
   * '<type>:<place>'. Throws with the server's message when refused. */
  incidentAction(scenario: string, kind: IncidentAction, target: string, role: Role, at: string,
    payload?: Record<string, string | number>): Promise<void>
  /** Incident types a person can open (the checkpoint library). */
  checkpointTypes(): Promise<CheckpointType[]>
  /** Server-side replay: a Snapshot every second; returns a stop function. Mock: none (local clock). */
  replay?(scenario: string, from: string, speed: number, onSnapshot: (s: Snapshot) => void, onEnd: (error?: string) => void): () => void
  /** A message typed in during the demo (stored and read like any other; nothing is sent). */
  live?(scenario: string, msg: LiveMessage): Promise<Message>
  /** 'I just walked in' at a moment (feature 13). */
  catchup(scenario: string, at: string | null): Promise<CatchUp>
  /** Management report (use case 3); optional: the mock has none. */
  report?(scenario: string, at: string | null): Promise<Report>
  /** Elia's 7 measures + decision-minutes per scenario (feature 14). */
  scorecard(): Promise<Scorecard>
  /** Fewest messages that close the gaps at a moment (feature 19). */
  align(scenario: string, at: string | null): Promise<AlignPlan>
}

export type LiveMessage = { sender: string; sender_cell: string | null; text: string; at: string }
