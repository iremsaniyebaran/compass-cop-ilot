// Scenario list, the chosen scenario and the shared clock (Cell and Phone follow the Wall's moment).
import { useEffect, useState } from 'react'
import { onClock, openingAt, readClock } from './session.ts'
import { useData } from './source.tsx'
import type { ScenarioInfo } from './types.ts'

export function useScenario() {
  const source = useData()
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [scenario, setScenario] = useState('S1')
  const [clock, setClock] = useState<string | null>(() => readClock('S1'))
  useEffect(() => {
    source.scenarios().then(setScenarios, () => undefined)
  }, [source])
  useEffect(() => onClock(() => setClock(readClock(scenario))), [scenario])
  const info = scenarios.find((s) => s.id === scenario)
  const at = clock ?? (info ? openingAt(info) : null)
  const choose = (id: string) => {
    setScenario(id)
    setClock(readClock(id))
  }
  return { scenarios, scenario, setScenario: choose, at, info }
}
