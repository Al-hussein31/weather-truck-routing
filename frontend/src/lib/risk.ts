import type { Risk, RouteOption } from './types'

export const LEVELS = ['Low', 'Moderate', 'High', 'Severe', 'No travel'] as const

/** Same order as LEVELS. Kept in step with the --risk-* colours in styles.css. */
export const LEVEL_COLORS = ['#5fb39a', '#f2c531', '#ee8522', '#d22f2f', '#4b1d52'] as const

const RGB = LEVEL_COLORS.map((hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16)))

export const MAX_SCORE = 5

/**
 * A continuous version of the risk level: 1.5 is halfway through Moderate.
 * The whole-number part is the level in the risk table, so a colour on the
 * heatmap means the same as a colour on a checkpoint.
 */
export function score(value: number, bounds: number[]): number {
  let level = 0
  while (level < 4 && value >= bounds[level]) level++
  const floor = level === 0 ? 0 : bounds[level - 1]
  // No Travel has no upper bound, so give it the width of the level below.
  const ceiling = level < 4 ? bounds[level] : bounds[3] * 1.3
  const share = ceiling > floor ? (value - floor) / (ceiling - floor) : 0
  return level + Math.min(Math.max(share, 0), 0.999)
}

/** Colours for 256 steps of score, as RGBA. Each level's own colour sits at its middle. */
export function buildPalette(): Uint8ClampedArray {
  const palette = new Uint8ClampedArray(256 * 4)
  for (let i = 0; i < 256; i++) {
    const at = Math.min(Math.max((i / 255) * MAX_SCORE - 0.5, 0), 4)
    const from = Math.floor(at)
    const to = Math.min(from + 1, 4)
    for (let channel = 0; channel < 3; channel++) {
      const a = RGB[from][channel]
      palette[i * 4 + channel] = a + (RGB[to][channel] - a) * (at - from)
    }
    // Calm areas stay light, so the map underneath is still readable.
    palette[i * 4 + 3] = 255 * Math.min(0.34 + at * 0.24, 0.82)
  }
  return palette
}

export interface Band {
  risk: Risk
  from: number
  to: number
}

/** Stretches of one risk level along a route, measured in miles or in seconds. */
export function bands(route: RouteOption, unit: 'mile' | 'seconds'): Band[] {
  const { checkpoints } = route
  const end = unit === 'mile' ? route.miles : route.seconds
  const result: Band[] = []
  checkpoints.forEach((checkpoint, i) => {
    const next = checkpoints[i + 1]
    const from = result.at(-1)?.to ?? 0
    const to = next ? (checkpoint[unit] + next[unit]) / 2 : end
    const last = result.at(-1)
    if (last?.risk === checkpoint.risk) last.to = to
    else result.push({ risk: checkpoint.risk, from, to })
  })
  return result
}
