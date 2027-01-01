import { buildPalette, MAX_SCORE, score } from './risk'
import type { Bounds, Condition, HeatGrid, LngLat } from './types'

export type HeatLayer = 'risk' | Condition

const CONDITIONS: Condition[] = ['wind', 'rain', 'snow']
const PIXEL_BUDGET = 60_000
const HOUR_MS = 3_600_000
/** Full colour up to the first distance from a route, gone by the second, in grid cells. */
const FADE = [0.55, 1.35]

const mercator = (lat: number) => (Math.asinh(Math.tan((lat * Math.PI) / 180)) * 180) / Math.PI

const latitude = (y: number) => (Math.atan(Math.sinh((y * Math.PI) / 180)) * 180) / Math.PI

/** Points along the routes in grid coordinates, close enough together to measure from. */
function trace(grid: HeatGrid, lines: LngLat[][]): Float32Array {
  const points: number[] = []
  for (const line of lines) {
    let [x, y] = [Infinity, Infinity]
    for (const [lng, lat] of line) {
      const nextX = (lng - grid.west) / grid.step
      const nextY = (grid.north - mercator(lat)) / grid.step
      const pieces = Number.isFinite(x) ? Math.ceil(Math.hypot(nextX - x, nextY - y) / 0.25) : 1
      // Skip points that are closer than a pixel or two to the last one kept.
      if (pieces <= 1 && Math.hypot(nextX - x, nextY - y) < 0.15) continue
      for (let i = 1; i <= pieces; i++) {
        const share = i / pieces
        points.push(
          pieces > 1 ? x + (nextX - x) * share : nextX,
          pieces > 1 ? y + (nextY - y) * share : nextY,
        )
      }
      ;[x, y] = [nextX, nextY]
    }
  }
  return Float32Array.from(points)
}

/** Value of an hourly series at a fractional index, held flat past either end. */
function sample(series: number[], at: number): number {
  const clamped = Math.min(Math.max(at, 0), series.length - 1)
  const before = Math.floor(clamped)
  const after = Math.min(before + 1, series.length - 1)
  return series[before] + (series[after] - series[before]) * (clamped - before)
}

/**
 * Paints the weather grid for any moment into a small canvas.
 *
 * Which grid cells feed each pixel never changes, so that is worked out once.
 * A redraw is then a few numbers per pixel, which takes about a millisecond.
 */
export class HeatField {
  readonly canvas: HTMLCanvasElement
  readonly corners: [LngLat, LngLat, LngLat, LngLat]

  private readonly grid: HeatGrid
  private readonly bounds: Bounds
  private readonly image: ImageData
  private readonly palette = buildPalette()
  /** For each painted pixel: its index, four cells with weights, and its opacity. */
  private readonly pixels: Uint32Array
  private readonly cells: Int16Array
  private readonly weights: Float32Array
  private readonly fade: Float32Array
  private readonly scores: Float32Array

  constructor(grid: HeatGrid, bounds: Bounds, lines: LngLat[][], canvas: HTMLCanvasElement) {
    this.grid = grid
    this.bounds = bounds
    this.canvas = canvas
    this.scores = new Float32Array(grid.cells.length)

    const scale = Math.max(
      3,
      Math.min(16, Math.floor(Math.sqrt(PIXEL_BUDGET / (grid.columns * grid.rows)))),
    )
    const width = grid.columns * scale
    const height = grid.rows * scale
    canvas.width = width
    canvas.height = height
    this.image = new ImageData(width, height)

    const path = trace(grid, lines)
    const cellAt = new Map(grid.cells.map((position, i) => [position, i]))
    const pixels: number[] = []
    const cells: number[] = []
    const weights: number[] = []
    const fade: number[] = []
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        // A cell's value sits at the centre of its block of pixels.
        const column = (x + 0.5) / scale - 0.5
        const row = (y + 0.5) / scale - 0.5
        const left = Math.floor(column)
        const top = Math.floor(row)
        const near: [number, number][] = []
        let coverage = 0
        for (const [r, c] of [
          [0, 0],
          [0, 1],
          [1, 0],
          [1, 1],
        ]) {
          const weight = Math.abs(1 - r - (row - top)) * Math.abs(1 - c - (column - left))
          const inside = left + c >= 0 && left + c < grid.columns
          const cell = inside ? cellAt.get((top + r) * grid.columns + left + c) : undefined
          if (cell !== undefined) coverage += weight
          near.push([cell ?? 0, cell === undefined ? 0 : weight])
        }
        if (coverage < 0.02) continue
        let nearest = Infinity
        for (let i = 0; i < path.length; i += 2) {
          const distance = (path[i] - column) ** 2 + (path[i + 1] - row) ** 2
          if (distance < nearest) nearest = distance
        }
        const closeness = (FADE[1] - Math.sqrt(nearest)) / (FADE[1] - FADE[0])
        if (closeness <= 0) continue
        const strength = Math.min(closeness, 1)
        pixels.push(y * width + x)
        for (const [cell, weight] of near) {
          cells.push(cell)
          weights.push(weight / coverage)
        }
        fade.push(strength * strength * (3 - 2 * strength))
      }
    }
    this.pixels = Uint32Array.from(pixels)
    this.cells = Int16Array.from(cells)
    this.weights = Float32Array.from(weights)
    this.fade = Float32Array.from(fade)

    const west = grid.west - grid.step / 2
    const east = west + grid.columns * grid.step
    const north = latitude(grid.north + grid.step / 2)
    const south = latitude(grid.north + grid.step / 2 - grid.rows * grid.step)
    this.corners = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ]
  }

  /** The risk score of every cell at a moment. */
  scoresAt(moment: number, layer: HeatLayer): Float32Array {
    const hours = (moment - Date.parse(this.grid.start)) / HOUR_MS
    const shown = layer === 'risk' ? CONDITIONS : [layer]
    for (let cell = 0; cell < this.scores.length; cell++) {
      let worst = 0
      for (const condition of shown) {
        // Rain and snow are totals for the hour before each timestamp, so each
        // value belongs to the middle of that hour. Wind is read on the hour.
        const at = condition === 'wind' ? hours : hours + 0.5
        const value = sample(this.grid[condition][cell], at)
        worst = Math.max(worst, score(value, this.bounds[condition]))
      }
      this.scores[cell] = worst
    }
    return this.scores
  }

  draw(moment: number, layer: HeatLayer): void {
    const scores = this.scoresAt(moment, layer)
    const { cells, weights, palette, fade } = this
    const { data } = this.image
    for (let i = 0; i < this.pixels.length; i++) {
      const k = i * 4
      const value =
        scores[cells[k]] * weights[k] +
        scores[cells[k + 1]] * weights[k + 1] +
        scores[cells[k + 2]] * weights[k + 2] +
        scores[cells[k + 3]] * weights[k + 3]
      const color = Math.min(255, Math.round((value / MAX_SCORE) * 255)) * 4
      const pixel = this.pixels[i] * 4
      data[pixel] = palette[color]
      data[pixel + 1] = palette[color + 1]
      data[pixel + 2] = palette[color + 2]
      data[pixel + 3] = palette[color + 3] * fade[i]
    }
    const context = this.canvas.getContext('2d')
    context?.putImageData(this.image, 0, 0)
  }
}
