// What this device remembers (feature 15): the chosen role, the scenario clock shared by the views, and the
// last picture for offline use. Only localStorage: no login, nothing personal leaves the browser.
import type { Role, Snapshot } from './types.ts'

const ROLE = 'copilot.role'
const CLOCK = 'copilot.clock'
const LAST = 'copilot.lastSnapshot'

/** Elia cells a person can pick (productContext.md -> Hücre kodları). */
export const CELLS = ['Main crisis room', 'CCC', 'CCI', 'CCP', 'CCNO', 'CC-Sud', 'NCC'] as const
/** Field teams (roster) and the regional cell whose incidents they work on (Field North: Flanders + Brussels). */
export const FIELD_TEAMS: Record<string, string> = { 'Field North': 'CCNO', 'Field South': 'CC-Sud' }

export function readRole(): Role | null {
  try {
    const raw = localStorage.getItem(ROLE)
    const r = raw ? (JSON.parse(raw) as Role) : null
    return r && [1, 2, 3].includes(r.level) && r.cell && r.name ? r : null
  } catch {
    return null
  }
}

export function saveRole(role: Role): void {
  localStorage.setItem(ROLE, JSON.stringify(role))
}

export function home(role: Role): string {
  return role.level === 3 ? '/wall' : role.level === 2 ? `/cell/${encodeURIComponent(role.cell)}` : '/phone'
}

/** The scenario moment the Wall shows; Cell and Phone follow it (also across tabs on this device). */
export function readClock(scenario: string): string | null {
  try {
    const c = JSON.parse(localStorage.getItem(CLOCK) ?? 'null') as { scenario: string; at: string } | null
    return c && c.scenario === scenario ? c.at : null
  } catch {
    return null
  }
}

const SCENARIO = 'copilot.scenario'

/** The scenario last picked on this device, so every screen (Wall, Phone, preview, report) opens on the same one. */
export function readScenario(): string {
  return localStorage.getItem(SCENARIO) ?? 'S1'
}

export function saveScenario(scenario: string): void {
  localStorage.setItem(SCENARIO, scenario)
}

export function saveClock(scenario: string, at: string): void {
  localStorage.setItem(CLOCK, JSON.stringify({ scenario, at }))
}

export function onClock(handler: () => void): () => void {
  const listener = (e: StorageEvent) => e.key === CLOCK && handler()
  window.addEventListener('storage', listener)
  return () => window.removeEventListener('storage', listener)
}

export function rememberSnapshot(s: Snapshot): void {
  try {
    localStorage.setItem(LAST, JSON.stringify(s))
  } catch {
    /* storage full: the offline copy is a convenience */
  }
}

export function lastSnapshot(scenario: string): Snapshot | null {
  try {
    const s = JSON.parse(localStorage.getItem(LAST) ?? 'null') as Snapshot | null
    return s && s.scenario === scenario ? s : null
  } catch {
    return null
  }
}

const OFFSET = '+01:00' // the three scenarios are winter days (CET); databaseSchema.md -> Bilinen sınırlar

export function scenarioRange(s: { date: string; start: string; end: string }) {
  return { start: `${s.date}T${s.start}:00${OFFSET}`, end: `${s.date}T${s.end}:00${OFFSET}` }
}

/** Until someone moves the clock: 17:10 if the scenario runs then (the S1 demo moment), else its end. */
export function openingAt(s: { date: string; start: string; end: string }): string {
  const r = scenarioRange(s)
  const t = `${s.date}T17:10:00${OFFSET}`
  return t >= r.start && t <= r.end ? t : r.end
}
