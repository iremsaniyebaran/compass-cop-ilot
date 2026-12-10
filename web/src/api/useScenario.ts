// Scenario list, the chosen scenario and the shared clock (Cell and Phone follow the Wall's moment).
import { useEffect, useState } from 'react'
import { onClock, openingAt, readClock, readScenario, saveScenario } from './session.ts'
import { useData } from './source.tsx'
import type { ScenarioInfo } from './types.ts'

export function useScenario() {
  const source = useData()
  const [scenarios, setScenarios] = useState<ScenarioInfo[]>([])
  const [scenario, setScenario] = useState(readScenario)
  const [clock, setClock] = useState<string | null>(() => readClock(readScenario()))
  useEffect(() => {
    source.scenarios().then(setScenarios, () => undefined)
  }, [source])
  useEffect(() => onClock(() => setClock(readClock(scenario))), [scenario])
  const info = scenarios.find((s) => s.id === scenario)
  const at = clock ?? (info ? openingAt(info) : null)
  const choose = (id: string) => {
    saveScenario(id)
    setScenario(id)
    setClock(readClock(id))
  }
  return { scenarios, scenario, setScenario: choose, at, info }
}
