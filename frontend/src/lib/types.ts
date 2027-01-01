/** The five levels from the brief, 0 (Low) to 4 (No Travel). */
export type Risk = 0 | 1 | 2 | 3 | 4
export type Condition = 'wind' | 'rain' | 'snow'
export type Bounds = Record<Condition, number[]>

export interface Place {
  label: string
  lat: number
  lng: number
  timezone: string
}

export interface TripRequest {
  origin: Place
  destination: Place
  /** Local time at the origin, as 2027-01-31T08:00 */
  departure: string
  loadLb: number
  intervalMiles: number
}

export interface Checkpoint {
  mile: number
  lat: number
  lng: number
  seconds: number
  eta: string
  timezone: string
  covers_miles: number
  wind: number
  gust: number
  rain: number
  snow: number
  risk: Risk
  cause: Condition | null
}

export type LngLat = [number, number]

export interface RouteOption {
  id: string
  name: string
  miles: number
  seconds: number
  line: LngLat[]
  /** Seconds since departure at each point of `line`. */
  line_seconds: number[]
  miles_by_risk: number[]
  average_risk: number
  worst_risk: Risk
  checkpoints: Checkpoint[]
}

export interface Plan {
  departure: string
  timezone: string
  bounds: Bounds
  recommendation: { route_id: string; safe: boolean; reason: string }
  routes: RouteOption[]
  truck_routing: boolean
}

/** Hourly values for the grid cells near the routes. */
export interface HeatGrid {
  start: string
  frames: number
  west: number
  /** Web Mercator y, in degrees */
  north: number
  step: number
  columns: number
  rows: number
  cells: number[]
  wind: number[][]
  rain: number[][]
  snow: number[][]
}
