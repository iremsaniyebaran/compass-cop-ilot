// Plain-language card text for the simple Wall: one sentence anyone understands in two seconds (a minister's
// cabinet, the night shift), built by rules from the alert itself. No scenario-specific text: the same rules run
// on every scenario. The technical line stays available under "Details".
import type { Alert, Belief, Incident } from './types.ts'

const PARTY: Record<string, string> = {
  fire: 'fire brigade', 'Fire & rescue': 'fire brigade', police: 'police', Police: 'police',
  DSO: 'distribution company', 'neighbour TSO': 'neighbouring grid operator', 'Neighbouring TSO': 'neighbouring grid operator',
  'FOD Economie': 'ministry (FOD Economie)', Cabinet: "minister's cabinet", NCCN: 'national crisis centre',
  'NCCN liaison': 'national crisis centre liaison', CCC: 'communication team', CCP: 'planning team',
  CCI: 'infrastructure team', CCNO: 'CC Noord', 'CC-Sud': 'CC Sud', NCC: 'national control centre',
  SOC: 'security centre', IT: 'IT', 'Main crisis room': 'crisis room', 'Grid user': 'grid user', Press: 'press',
  'Field North': 'field team North', 'Field South': 'field team South',
}
const ATTR: Record<string, string> = {
  status: 'status', earthed: 'earthing', loss_mw: 'capacity loss', customers_off: 'customers without power',
  eta: 'expected repair time', access: 'site access', load_shedding: 'load shedding', adequacy_margin: 'evening margin',
  location: 'location', cause: 'cause',
}
const VALUE: Record<string, string> = {
  in_service: 'back in service', out: 'out of service', partial: 'partly in service', yes: 'yes', no: 'no',
  prepared: 'prepared only', activated: 'activated', not_activated: 'not activated', released: 'released',
  local_only: 'local access only', blocked: 'blocked', open: 'open',
}

export const party = (p: string) => PARTY[p.trim()] ?? p.trim()
const the = (x: string) => (/^[a-z]/.test(x) ? `the ${x}` : x)
const attr = (a: string) => ATTR[a] ?? a.replace(/_/g, ' ')
const value = (v: string) => VALUE[v] ?? v.replace(/_/g, ' ')
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const list = (xs: string[]) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`)
const lastPart = (id: string) => id.slice(id.lastIndexOf(':') + 1)

export type Plain = { headline: string; body: string; asset: string | null }

/** Technical text made readable: source chips shortened to their time, codes turned into words. */
export function clean(text: string): string {
  return text
    .replace(/\((\d\d:\d\d) · [^)]*\)/g, '($1)')
    .replace(/since (\d\d:\d\d) \(\1\)/g, 'since $1')
    .replace(/\bsystem:/g, '')
    .replace(/\b(loss_mw|customers_off|adequacy_margin|load_shedding|eta)\b/g, (m) => ATTR[m] ?? m)
    .replace(/\b(in_service|not_activated|local_only)\b/g, (m) => VALUE[m] ?? m)
}
const short = (xs: string[]) => (xs.length > 3 ? `${xs.slice(0, 3).join(', ')} and ${xs.length - 3} more` : list(xs))
/** Names in a headline: up to two, else a count (the names go in the body and the who-knows row). */
const few = (xs: string[]) => (xs.length <= 2 ? list(xs.map(the)) : `${xs.length} parties`)

export type Name = (assetId: string) => string

function assetOf(a: Alert): string | null {
  const parts = a.id.split(':')
  if (a.kind === 'late_notification' && parts.length >= 5) return parts.slice(2, -2).join(':')
  if (a.kind === 'stale_team' || a.kind === 'customer_callback') return parts.slice(1, -2).join(':') || null
  if (a.kind === 'conflict') return parts.slice(1, -1).join(':') || null
  if (a.kind === 'field_report' && parts.length >= 3) return parts.slice(2).join(':') || null
  if (a.kind === 'step_report' && parts.length >= 4) return parts.slice(2, -1).join(':') || null
  return null
}

/** One card in plain words. `group` = the cards of the same step or fact (one per party), first one leading. */
export function plain(group: Alert[], name: Name): Plain {
  const a = group[0]
  const parties = group.map((x) => party(lastPart(x.id)))
  const asset = assetOf(a)
  const assetName = asset ? name(asset) : ''
  const w = a.what_changed
  switch (a.kind) {
    case 'late_notification': {
      const step = a.title.split(': ').slice(1).join(': ').replace(/\s*\([^)]*\)/g, '')
      const mins = /after (\d+) min/.exec(w)?.[1]
      const time = /passed at (\d\d:\d\d)/.exec(w)?.[1]
      const verb = parties.length > 1 ? "don't" : "doesn't"
      return {
        headline: `${cap(few(parties))} still ${verb} know: ${step.charAt(0).toLowerCase()}${step.slice(1)}`,
        body: `${assetName}: "${step}" at ${time ?? '–'}. Not told yet${mins ? ` after ${mins} min` : ''}: ${short(parties)}.`,
        asset,
      }
    }
    case 'obligation_due': {
      const who = party(a.title.replace(/ asked .*$/, ''))
      const ago = /asked (.+) ago/.exec(a.title)?.[1]
      return { headline: `${cap(the(who))} is waiting for an answer${ago ? ` (${ago})` : ''}`, body: w.replace(/\s*\(\d\d:\d\d ·[^)]*\)/, '').replace(/; due (\d\d:\d\d)$/, ' · due $1'), asset: null }
    }
    case 'outbound_check': {
      const m = /^(\d\d:\d\d) · (\w+) · .*? says (\S+) (\w+) ([^;]+); the picture then: ([^(]+)/.exec(w)
      if (m) {
        return {
          headline: `Our ${m[2].toLowerCase()} at ${m[1]} says ${value(m[5].trim())}; the confirmed ${attr(m[4])} is ${value(m[6].trim())}`,
          body: `${cap(name(m[3]))}. A correction should go out to everyone who got it.`, asset: m[3],
        }
      }
      break
    }
    case 'external_mismatch': {
      const m = /^(.+?) says (\S+) (\w+) ([^(]+)\(.*?; the picture: ([^(]+)/.exec(w)
      if (m) {
        return {
          headline: `${cap(the(party(m[1])))} says ${value(m[4].trim())} in public; the confirmed ${attr(m[3])} is ${value(m[5].trim())}`,
          body: `${cap(name(m[2]))}. Ask them to correct it; a draft is ready.`, asset: m[2],
        }
      }
      break
    }
    case 'stale_team': {
      const m = /^(.+?) is (.+?) since (\d\d:\d\d).*?; .+? last (?:said|heard) ([^(]+)/.exec(w)
      const verb = parties.length > 1 ? 'are' : 'is'
      if (m) {
        return {
          headline: `${cap(few(parties))} ${verb} working with an old figure`,
          body: `${m[1].replace(/ (\w+)$/, (_s, at: string) => ` ${attr(at)}`)}: they have ${value(m[4].trim())}, it is ${value(m[2].trim())} since ${m[3]}.${parties.length > 2 ? ` ${cap(short(parties))}.` : ''}`,
          asset,
        }
      }
      return { headline: `${cap(few(parties))} ${verb} working with an old figure`, body: clean(w), asset }
    }
    case 'customer_callback': {
      const m = /(\w+) is (.+?) since (\d\d:\d\d)/.exec(w)
      const what = m ? (m[1] === 'status' ? value(m[2]) : `${attr(m[1])} ${value(m[2])}`) : 'changed'
      return { headline: `Call back ${list(parties.map(the))}: ${assetName} is now ${what}`, body: m ? `Since ${m[3]}. They asked to be told.` : clean(w), asset }
    }
    case 'who_needs_to_know': {
      const ids = a.id.split(':')
      const id = ids.slice(1, -2).join(':')
      const thing = a.title.split(': ').slice(1).join(': ')
      const told = (w.split('not told yet: ')[1] ?? '').split(/\), /).map((x) => party(x.split(' (')[0])).filter(Boolean)
      const who = [...new Set(told)]
      const time = /\((\d\d:\d\d) ·/.exec(w)?.[1]
      return {
        headline: who.length <= 2 ? `${cap(few(who))} ${who.length > 1 ? "don't" : "doesn't"} know yet: ${thing}` : `${cap(thing)}: ${who.length} parties not told yet`,
        body: `Confirmed${time ? ` at ${time}` : ''}${a.who_should_act ? ` by ${the(party(a.who_should_act))}` : ''}. Not told yet: ${short(who)}.`,
        asset: id || null,
      }
    }
    case 'question': {
      const m = /^Open question: Can (.+?) confirm (.+)\?$/.exec(a.title)
      return { headline: m ? `Can ${the(party(m[1]))} confirm ${m[2]}?` : a.title, body: clean(w), asset: a.id.split(':').slice(1, -2).join(':') || null }
    }
    case 'decision_at_risk': {
      const summary = a.title.replace(/^Decision at risk: /, '')
      const m = /rests on .+? (\w+) ([^;]+); the picture: (.+?) since (\d\d:\d\d)/.exec(w)
      return {
        headline: `Decision on old information: ${summary}`,
        body: m ? `It assumed ${attr(m[1])} ${value(m[2].trim())}; it is ${value(m[3].trim())} since ${m[4]}.` : clean(w),
        asset: null,
      }
    }
    case 'update_needed': {
      const m = /^Published (\d\d:\d\d) · (\w+) · [^:]+: .+? (\w+) (.+?); now (.+?) \(/.exec(w)
      const what = a.title.replace(/^Update needed: what we published on /, '')
      return {
        headline: `What we published on ${what} is out of date`,
        body: m ? `Our ${m[2].toLowerCase()} at ${m[1]} said ${m[4]}; now ${m[5]}. An update is ready.` : clean(w),
        asset: null,
      }
    }
    case 'field_report': {
      // a field team opened an incident in the app: say who, in plain words, and fly the map there
      return { headline: a.title, body: clean(w.replace(/owner: (.+)\.$/, (_s, c: string) => `${cap(the(party(c)))} owns it.`)), asset: a.id.split(':').slice(2).join(':') || null }
    }
    case 'channel_down': {
      const m = /^(\w+) silent for (\d+) min/.exec(a.title)
      return { headline: m ? (m[2] === '0' ? `${m[1]} has gone quiet` : `No messages from ${m[1]} for ${m[2]} min`) : a.title, body: clean(w), asset: null }
    }
    case 'conflict': {
      const at = a.id.split(':').pop() ?? ''
      const m = /^(.+?) \((\d\d:\d\d) · (\w+) · ([^)]+)\) vs (.+?) \((\d\d:\d\d) · (\w+) · ([^)]+)\)/.exec(w)
      return {
        headline: `Two reports disagree on the ${attr(at)} of ${assetName}`,
        body: m ? `${cap(the(party(m[4])))} says ${value(m[1])} (${m[3]}, ${m[2]}); ${the(party(m[8]))} says ${value(m[5])} (${m[7]}, ${m[6]}).` : clean(w),
        asset,
      }
    }
  }
  return { headline: a.title, body: clean(w), asset }
}

export type Knows = { who: string; state: 'knows' | 'old' | 'unaware' }

/** Who knows the fact behind this card: the parties still waiting, and who already has it. */
export function knows(group: Alert[], incidents: Incident[], beliefs: Belief[]): Knows[] {
  const a = group[0]
  const waiting: Knows[] = group.map((x) => ({ who: party(lastPart(x.id)), state: 'unaware' }))
  if (a.kind === 'late_notification') {
    const parts = a.id.split(':')
    const incId = `${parts[1]}:${parts.slice(2, -2).join(':')}`
    const stepId = parts[parts.length - 2]
    const st = incidents.find((i) => i.id === incId)?.steps.find((s) => s.step_id === stepId)
    const told = [st?.confirmed_by, ...Object.keys(st?.notified ?? {})].filter((x): x is string => !!x)
    const have: Knows[] = [...new Set(told.map(party))].map((who) => ({ who, state: 'knows' }))
    return have.concat(waiting)
  }
  if (a.kind === 'stale_team') {
    const truth = /since \d\d:\d\d \([^)]*· ([^)]+)\)/.exec(a.what_changed)?.[1]
    const have: Knows[] = truth ? [{ who: party(truth), state: 'knows' }] : []
    return have.concat(waiting.map((k): Knows => ({ who: k.who, state: 'old' })))
  }
  const asset = assetOf(a)
  return beliefs
    .filter((b) => asset && b.asset_id === asset)
    .slice(0, 6)
    .map((b): Knows => ({ who: party(b.cell), state: b.level === 0 ? 'unaware' : b.current ? 'knows' : 'old' }))
}
