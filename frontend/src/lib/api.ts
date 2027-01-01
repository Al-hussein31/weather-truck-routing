import type { HeatGrid, Place, Plan, TripRequest } from './types'

const RETRY_MS = 12_000
const MAX_ATTEMPTS = 7

class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** Turn any error body into one sentence. Field errors arrive as { field: [text] }. */
function messageFrom(body: unknown): string {
  if (typeof body === 'string') return body
  if (Array.isArray(body)) return messageFrom(body[0])
  if (body && typeof body === 'object') return messageFrom(Object.values(body)[0])
  return 'Something went wrong on the server. Try again in a moment.'
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError('No connection to the server. Check your internet and try again.', 0)
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(messageFrom(body), response.status)
  return body as T
}

function post<T>(path: string, body: unknown, signal: AbortSignal): Promise<T> {
  return request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
}

const pause = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const timer = setTimeout(resolve, ms)
    signal.addEventListener('abort', () => {
      clearTimeout(timer)
      reject(signal.reason)
    })
  })

/** The free weather service has a per-minute limit, so wait it out instead of failing. */
async function patiently<T>(
  call: () => Promise<T>,
  signal: AbortSignal,
  onWait: () => void,
): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await call()
    } catch (error) {
      const busy = error instanceof ApiError && error.status === 429
      if (!busy || attempt === MAX_ATTEMPTS) throw error
      onWait()
      await pause(RETRY_MS, signal)
    }
  }
}

export const searchPlaces = (query: string, signal?: AbortSignal) =>
  request<Place[]>(`/api/places?q=${encodeURIComponent(query)}`, { signal })

export function planTrip(trip: TripRequest, signal: AbortSignal, onWait: () => void) {
  const at = ({ lat, lng }: Place) => ({ lat, lng })
  const body = {
    origin: at(trip.origin),
    destination: at(trip.destination),
    departure: trip.departure,
    load_lb: trip.loadLb,
    interval_miles: trip.intervalMiles,
  }
  return patiently(() => post<Plan>('/api/plan', body, signal), signal, onWait)
}

export function loadHeatmap(plan: Plan, signal: AbortSignal, onWait: () => void) {
  const body = { departure: plan.departure, lines: plan.routes.map((route) => route.line) }
  return patiently(() => post<HeatGrid>('/api/heatmap', body, signal), signal, onWait)
}
