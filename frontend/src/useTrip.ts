import { useCallback, useEffect, useRef, useState } from 'react'
import { loadHeatmap, planTrip } from './lib/api'
import type { HeatGrid, Plan, TripRequest } from './lib/types'

export type Status = 'idle' | 'loading' | 'waiting' | 'ready' | 'error'

interface TripState {
  status: Status
  error: string
  request: TripRequest | null
  plan: Plan | null
  heat: HeatGrid | null
  heatStatus: Status
}

const EMPTY: TripState = {
  status: 'idle',
  error: '',
  request: null,
  plan: null,
  heat: null,
  heatStatus: 'idle',
}

const text = (error: unknown) => (error instanceof Error ? error.message : String(error))

/** Plans a trip, shows the routes as soon as they arrive, then loads the heatmap. */
export function useTrip() {
  const [state, setState] = useState(EMPTY)
  const running = useRef<AbortController | null>(null)

  useEffect(() => () => running.current?.abort(), [])

  const plan = useCallback(async (request: TripRequest) => {
    running.current?.abort()
    const { signal } = (running.current = new AbortController())
    const update = (change: Partial<TripState>) => {
      if (!signal.aborted) setState((before) => ({ ...before, ...change }))
    }

    setState({ ...EMPTY, status: 'loading', request })
    let result: Plan
    try {
      result = await planTrip(request, signal, () => update({ status: 'waiting' }))
    } catch (error) {
      update({ status: 'error', error: text(error) })
      return
    }
    update({ status: 'ready', plan: result, heatStatus: 'loading' })
    try {
      const heat = await loadHeatmap(result, signal, () => update({ heatStatus: 'waiting' }))
      update({ heat, heatStatus: 'ready' })
    } catch {
      update({ heatStatus: 'error' })
    }
  }, [])

  return { ...state, planTrip: plan }
}
