// Shared top bar (productContext.md -> Ortak üst çubuk): name · scenario · clock · channels · role badge.
import { Link } from 'react-router'
import ThemeSwitch from './ThemeSwitch.tsx'
import { hhmm, longDate } from '../api/format.ts'
import type { ChannelHealth, Role, ScenarioInfo } from '../api/types.ts'
import ChannelStrip from './ChannelStrip.tsx'

const LEVEL = { 1: 'Field', 2: 'Cell', 3: 'Crisis management' } as const

type Props = {
  scenarios: ScenarioInfo[]
  scenario: string
  onScenario: (id: string) => void
  at: string | null
  channels: Record<string, ChannelHealth>
  role: Role
}

export default function TopBar({ scenarios, scenario, onScenario, at, channels, role }: Props) {
  const info = scenarios.find((s) => s.id === scenario)
  return (
    <header className="topbar wall-top">
      <span className="brand hide-phone">COP-ilot</span>
      <select aria-label="Scenario" value={scenario} onChange={(e) => onScenario(e.target.value)}>
        {scenarios.map((s) => (
          <option key={s.id} value={s.id}>
            {s.id} {s.label}
          </option>
        ))}
      </select>
      <time className="clock" dateTime={at ?? undefined} title={info ? longDate(info.date) : undefined}>
        {hhmm(at)}
      </time>
      <ChannelStrip channels={channels} />
      <ThemeSwitch className="btn small hide-phone" />
      <Link className="topbar-link hide-phone" to="/overview" title="Light overview (feature 22)">Overview</Link>
      <Link className="role-badge" to="/" title="Switch role">
        {role.cell} · {LEVEL[role.level]}
      </Link>
    </header>
  )
}
