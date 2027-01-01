import type { LngLat, RouteOption } from './types'

/** Where the truck is, a number of seconds after departure. */
export function positionAt(route: RouteOption, seconds: number): LngLat {
  const { line, line_seconds: times } = route
  if (seconds <= 0) return line[0]
  if (seconds >= times[times.length - 1]) return line[line.length - 1]
  let low = 0
  let high = times.length - 1
  while (high - low > 1) {
    const middle = (low + high) >> 1
    if (times[middle] <= seconds) low = middle
    else high = middle
  }
  const share = (seconds - times[low]) / (times[high] - times[low] || 1)
  const [a, b] = [line[low], line[high]]
  return [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share]
}

/** The point of a route that is farthest from the others: a clear spot for its label. */
export function labelPoint(route: RouteOption, others: RouteOption[]): LngLat {
  const samples = (option: RouteOption) =>
    Array.from({ length: 41 }, (_, i) => positionAt(option, (option.seconds * i) / 40))
  const taken = others.flatMap(samples)
  const own = samples(route).slice(4, -4)
  if (!taken.length) return own[Math.floor(own.length / 2)]
  const gap = ([x, y]: LngLat) => Math.min(...taken.map(([u, v]) => (x - u) ** 2 + (y - v) ** 2))
  return own.reduce((best, point) => (gap(point) > gap(best) ? point : best))
}

export function boundsOf(routes: RouteOption[]): [LngLat, LngLat] {
  const points = routes.flatMap((route) => route.line)
  const lngs = points.map(([lng]) => lng)
  const lats = points.map(([, lat]) => lat)
  const low = (values: number[]) => values.reduce((a, b) => Math.min(a, b))
  const high = (values: number[]) => values.reduce((a, b) => Math.max(a, b))
  return [
    [low(lngs), low(lats)],
    [high(lngs), high(lats)],
  ]
}
