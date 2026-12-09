// Mock data for the Wall (feature 10) until the UI is approved and wired to the API.
// Team-written: invented places (Testville, Otherburg...), invented messages. No Elia text.
import type {
  Alert,
  AssetState,
  DataSource,
  Draft,
  GeoJson,
  Message,
  ScenarioInfo,
} from './types.ts'

const DAY = '2027-01-19'
const t = (hm: string) => `${DAY}T${hm}:00+01:00`
const before = (a: string, b: string) => new Date(a).getTime() <= new Date(b).getTime()

export const MOCK_SCENARIOS: ScenarioInfo[] = [
  { id: 'S1', label: 'Winter storm', date: DAY, start: '13:45', end: '21:00' },
  { id: 'S2', label: 'Substation fire', date: '2027-02-11', start: '07:35', end: '13:00' },
  { id: 'S3', label: 'Cyber + sabotage', date: '2027-02-25', start: '08:50', end: '16:30' },
]

const MESSAGES: Message[] = [
  ['m1', '15:50', 'whatsapp', 'Nora North', 'CCNO', 'Line 380.901 tripped, conductor lying on the motorway near Testville.'],
  ['m2', '16:10', 'call', 'Officer on duty', 'Fire & rescue', 'Brandweer: is de lijn geaard? We blijven op 30 m afstand.'],
  ['m3', '16:57', 'teams', 'Ivo Infra', 'CCI', '380.901 earthed at both ends.'],
  ['m4', '17:18', 'call', 'Officer on duty', 'Fire & rescue', 'We wachten nog steeds op bevestiging van de aarding.'],
  ['m5', '15:05', 'email', 'Carl Comms', 'CCC', 'Press line: about 2.4 GW offshore wind temporarily unavailable.'],
  ['m6', '15:20', 'teams', 'Dana Dispatch', 'NCC', 'Correction: offshore loss is 1.6 GW, not 2.4 GW.'],
  ['m7', '16:40', 'call', 'Duty officer', 'FOD Economie', 'Please send us an update every 30 minutes.'],
  ['m8', '16:45', 'whatsapp', 'Sam South', 'CC-Sud', 'Testville-Sud substation iced, one transformer out.'],
  ['m9', '17:05', 'teams', 'Paula Planning', 'CCP', 'Customers without power in Kempenveld: about 12,000.'],
  ['m10', '17:12', 'call', 'DSO desk', 'DSO', 'We count 21,000 customers out in Kempenveld.'],
  ['m11', '17:30', 'teams', 'Paula Planning', 'CCP', '150.71 back in service at 17:28.'],
  ['m12', '17:40', 'whatsapp', 'Sam South', 'CC-Sud', 'Still planning around 150.71 being out?'],
].map(([id, hm, channel, sender, cell, text]) => ({
  id: `S1/${channel}/mock#${id}`,
  scenario: 'S1',
  channel,
  sent_at: t(hm),
  sender,
  sender_role: null,
  sender_cell: cell,
  sender_org: null,
  recipients: [],
  conversation: null,
  lang: /\b(de|is|We)\b/.test(text) && channel === 'call' ? 'nl' : 'en',
  text,
  outbound: false,
}))
const mid = (n: number) => MESSAGES[n - 1].id

type Timed<T> = T & { from: string; until?: string }

const ASSETS: Timed<AssetState>[] = [
  asset('380.901', 'status', 'out', 'confirmed', 'high', 'current', '15:50', 'CCNO', [1]),
  asset('380.901', 'earthed', 'no', 'unconfirmed', 'medium', 'current', '16:10', 'Fire & rescue', [2], '16:57'),
  asset('380.901', 'earthed', 'yes', 'confirmed', 'high', 'current', '16:57', 'CCI', [3]),
  asset('system:offshore', 'capacity_loss', '1.6 GW', 'confirmed', 'high', 'current', '15:20', 'NCC', [6]),
  asset('T002', 'status', 'partial', 'confirmed', 'medium', 'uncertain', '16:45', 'CC-Sud', [8]),
  asset('150.71', 'status', 'out', 'confirmed', 'high', 'current', '15:30', 'CCP', [9], '17:28'),
  asset('150.71', 'status', 'in_service', 'confirmed', 'high', 'current', '17:28', 'CCP', [11]),
  asset('area:Kempenveld', 'customers_out', '12,000', 'unconfirmed', 'low', 'current', '17:05', 'CCP', [9]),
]

function asset(
  asset_id: string, attribute: string, value: string, kind: AssetState['kind'], score: AssetState['score'],
  freshness: AssetState['freshness'], hm: string, by: string, msgs: number[], until?: string,
): Timed<AssetState> {
  return {
    asset_id, attribute, value, kind, score, freshness,
    score_reasons: [`Reported by ${by}`],
    last_confirmed_at: t(hm), last_confirmed_by: by, who_can_confirm: by,
    supporting_claim_ids: msgs.map((n) => `${mid(n)}/c0`), conflicting_claim_ids: [],
    as_of: t(hm), from: t(hm), until: until ? t(until) : undefined,
  }
}

const draft = (id: string, to: string, lang: string, text: string): Draft => ({
  id, to, lang, text, based_on_claim_ids: [], status: 'proposed', approved_by: null, approved_at: null,
})

const ALERTS: Timed<Alert>[] = [
  {
    id: 'late_notification:e40:earthed:fire', kind: 'late_notification', severity: 'red',
    title: 'Fire & rescue still waiting: Line earthed',
    what_changed: "380.901: 'Line earthed' passed at 16:57; Fire & rescue not told after 13 min",
    decision_at_risk: 'Fire brigade keeps 30 m away and cannot extinguish the car',
    who_should_act: 'CCNO', evidence_message_ids: [mid(3), mid(2)], created_at: t('16:57'),
    draft: draft('d-e40', 'Fire & rescue', 'nl', 'Lijn 380.901 is sinds 16:57 aan beide kanten geaard. U mag naderen en blussen.'),
    from: t('17:02'), until: t('17:41'),
  },
  {
    id: 'obligation:fod', kind: 'obligation_due', severity: 'red', title: 'FOD Economie asked 32 min ago',
    what_changed: 'Update every 30 minutes; due 17:10', decision_at_risk: null, who_should_act: 'CCC',
    evidence_message_ids: [mid(7)], created_at: t('17:10'), draft: null, from: t('17:10'), until: t('17:45'),
  },
  {
    id: 'conflict:kempenveld', kind: 'conflict', severity: 'amber', title: 'Conflict: Kempenveld customers out',
    what_changed: 'CCP says 12,000, the DSO says 21,000', decision_at_risk: 'Customer figure in the 17:30 press line',
    who_should_act: 'CCP', evidence_message_ids: [mid(9), mid(10)], created_at: t('17:12'), draft: null, from: t('17:12'),
  },
  {
    id: 'outbound_check:press-1505', kind: 'outbound_check', severity: 'amber',
    title: 'Outgoing text contradicts the picture',
    what_changed: 'Press line says 2.4 GW; corrected to 1.6 GW at 15:20', decision_at_risk: null,
    who_should_act: 'CCC', evidence_message_ids: [mid(5), mid(6)], created_at: t('15:20'),
    draft: draft('d-press', 'Press', 'en', 'Update: about 1.6 GW of offshore wind is temporarily unavailable (not 2.4 GW).'),
    from: t('15:20'),
  },
  {
    id: 'stale_team:150.71:status:CC-Sud', kind: 'stale_team', severity: 'amber',
    title: 'CC-Sud is working with old information',
    what_changed: '150.71 back in service at 17:28; CC-Sud still plans around it being out',
    decision_at_risk: 'Load transfer plan for Testville-Sud', who_should_act: 'CCP',
    evidence_message_ids: [mid(11), mid(12)], created_at: t('17:40'),
    draft: draft('d-sud', 'CC-Sud', 'fr', 'La ligne 150.71 est de nouveau en service depuis 17:28.'),
    from: t('17:40'),
  },
  {
    id: 'question:t002', kind: 'question', severity: 'amber', title: 'Open question: is the second transformer at Testville-Sud iced too?',
    what_changed: 'Only one field report (16:45); CC-Sud can confirm', decision_at_risk: null, who_should_act: 'CC-Sud',
    evidence_message_ids: [mid(8)], created_at: t('16:45'), draft: null, from: t('16:45'),
  },
]

export const MOCK_GEO: GeoJson = {
  type: 'FeatureCollection',
  features: [
    line('380.901', 'Testville – Otherburg 380 kV', 380, [[4.0, 51.0], [4.12, 51.05], [4.2, 51.1]]),
    line('150.71', 'Testville – Testville-Sud 150 kV', 150, [[4.0, 51.0], [4.05, 50.75], [4.1, 50.5]]),
    point('T002', 'Testville-Sud', 150, [4.1, 50.5]),
    point('T001', 'Testville', 380, [4.0, 51.0]),
    point('T003', 'Otherburg', 380, [4.2, 51.1]),
  ],
}

function line(asset_id: string, name: string, kv: number, coordinates: [number, number][]) {
  return { type: 'Feature' as const, geometry: { type: 'LineString' as const, coordinates }, properties: { asset_id, name, kv, status: 'unknown' } }
}
function point(asset_id: string, name: string, kv: number, coordinates: [number, number]) {
  return { type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates }, properties: { asset_id, name, kv, status: 'unknown' } }
}

const live = <T,>(rows: Timed<T>[], at: string) =>
  rows.filter((r) => before(r.from, at) && !(r.until && before(r.until, at)))

const decided = new Map<string, Pick<Draft, 'status' | 'approved_by' | 'approved_at' | 'text'>>()

export const mockSource: DataSource = {
  async scenarios() {
    return MOCK_SCENARIOS
  },
  async snapshot(scenario, at) {
    const when = at ?? t('21:00')
    const alerts = live(ALERTS, when)
      .map(({ from: _f, until: _u, ...a }) => {
        const d = a.draft && decided.get(a.draft.id)
        return d && a.draft ? { ...a, draft: { ...a.draft, ...d } } : a
      })
      .sort((a, b) => Number(a.severity !== 'red') - Number(b.severity !== 'red') || a.created_at.localeCompare(b.created_at))
    const assets = live(ASSETS, when).map(({ from: _f, until: _u, ...a }) => a)
    return {
      scenario, at: when, assets, alerts, incidents: [], beliefs: [], obligations: [], mismatches: [], questions: [],
      channels: { teams: 'online', whatsapp: before(t('17:20'), when) && !before(t('17:35'), when) ? 'late' : 'online',
        jabber: 'online', email: 'online', call: 'online', logging: 'online', eecomm: 'online' },
    }
  },
  async message(id) {
    const m = MESSAGES.find((x) => x.id === id)
    if (!m) throw new Error('Source message not found.')
    return m
  },
  async geo() {
    return MOCK_GEO
  },
  async act(_scenario, kind, d, role, at, text) {
    decided.set(d.id, {
      status: kind === 'approve_draft' ? 'approved' : kind === 'edit_draft' ? 'edited' : 'rejected',
      approved_by: role.name, approved_at: at, text: text ?? d.text,
    })
  },
}
