/** The "lapse moment": status changes from the last Time Machine jump, so pages can animate them once. */
import { useSyncExternalStore } from 'react'
import type { TimeMachineResult } from './api'

let current: TimeMachineResult | null = null
const listeners = new Set<() => void>()

export function publishLapseMoment(result: TimeMachineResult | null): void {
  current = result
  for (const l of listeners) l()
}

export function useLapseMoment(): TimeMachineResult | null {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => current,
  )
}

/** Rule ids changed by the last jump (for the colour-drain animation). */
export function changedRuleIds(moment: TimeMachineResult | null): Set<string> {
  return new Set(moment?.changes.map((c) => c.rule_id) ?? [])
}
