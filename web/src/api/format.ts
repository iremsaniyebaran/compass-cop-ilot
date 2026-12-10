// Display formats (productContext.md -> Görüntüleme biçimleri). Times are shown in Brussels time.
import type { AlignMessage, ClaimKind, Draft, Freshness, Score } from './types.ts'

const TZ = 'Europe/Brussels'

export function hhmm(iso: string | null | undefined): string {
  if (!iso) return '–'
  return new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: TZ }).format(
    new Date(iso),
  )
}

export function longDate(day: string): string {
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(
    new Date(`${day}T00:00:00Z`),
  )
}

export function duration(minutes: number): string {
  const m = Math.max(0, Math.round(minutes))
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`
}

export function minutesBetween(from: string, to: string): number {
  return (new Date(to).getTime() - new Date(from).getTime()) / 60000
}

const CHANNEL: Record<string, string> = { eecomm: 'EECOMM', sms: 'SMS' }
export function channelName(channel: string): string {
  return CHANNEL[channel] ?? channel.charAt(0).toUpperCase() + channel.slice(1)
}

/** '16:57 · Teams · CCI' */
export function chip(sentAt: string, channel: string, cell: string | null): string {
  return [hhmm(sentAt), channelName(channel), cell].filter(Boolean).join(' · ')
}

/** Message id of a claim id: 'S1/teams/General#34/c0' -> 'S1/teams/General#34'. */
export function messageOfClaim(claimId: string): string {
  return claimId.replace(/\/c\d+$/, '')
}

export const LABEL: Record<ClaimKind, string> = {
  confirmed: 'Confirmed',
  unconfirmed: 'Unconfirmed',
  question: 'Open question',
}
export const SCORE: Record<Score, string> = { high: 'High', medium: 'Medium', low: 'Low' }

export function freshnessText(f: Freshness, lastConfirmedAt: string | null, at: string): string {
  if (f === 'current') return 'Current'
  if (f === 'expired') return 'Out of date'
  return lastConfirmedAt ? `Not confirmed for ${duration(minutesBetween(lastConfirmedAt, at))}` : 'Not confirmed'
}

export type StatusColor = 'red' | 'amber' | 'green' | 'grey'
export function statusColor(value: string | undefined): StatusColor {
  if (value === 'out') return 'red'
  if (value === 'partial') return 'amber'
  if (value === 'in_service') return 'green'
  return 'grey'
}
export function statusText(value: string | undefined): string {
  if (!value) return 'Unknown'
  return value === 'in_service' ? 'In service' : value.charAt(0).toUpperCase() + value.slice(1).replace(/_/g, ' ')
}

/** A planned message (feature 19) as a draft, so it is approved, edited or rejected like any other. */
export function planDraft(m: AlignMessage): Draft {
  return { id: m.id, to: m.to, lang: m.lang, text: m.draft_text, based_on_claim_ids: m.claim_ids,
    status: 'proposed', approved_by: null, approved_at: null }
}
