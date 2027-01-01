import { beforeAll, describe, expect, it } from 'vitest'
import { duration, nextHourAt, riskMiles } from './format'
import { HeatField } from './heat'
import { bands, score } from './risk'
import { positionAt } from './route'
import type { Bounds, Checkpoint, HeatGrid, RouteOption } from './types'

const LIGHT: Bounds = { wind: [25, 35, 45, 55], rain: [0.1, 0.25, 0.5, 1], snow: [0.5, 1, 2, 3] }
const VERY_HEAVY: Bounds = { ...LIGHT, wind: [25, 35, 35, 45] }

describe('score', () => {
  it('has the risk level as its whole-number part', () => {
    const level = (value: number, bounds = LIGHT.wind) => Math.floor(score(value, bounds))
    expect([0, 24.9, 25, 34.9, 35, 45, 55, 90].map((v) => level(v))).toEqual([
      0, 0, 1, 1, 2, 3, 4, 4,
    ])
  })

  it('follows the load rules sent by the server', () => {
    expect(Math.floor(score(40, VERY_HEAVY.wind))).toBe(3)
    expect(Math.floor(score(46, VERY_HEAVY.wind))).toBe(4)
  })

  it('rises smoothly inside a level', () => {
    expect(score(30, LIGHT.wind)).toBeCloseTo(1.5)
  })
})

describe('HeatField', () => {
  beforeAll(() => {
    globalThis.ImageData ??= class {
      data: Uint8ClampedArray
      constructor(width: number, height: number) {
        this.data = new Uint8ClampedArray(width * height * 4)
      }
    } as unknown as typeof ImageData
  })

  const grid: HeatGrid = {
    start: '2027-01-02T14:00:00+00:00',
    frames: 3,
    west: -100,
    north: 40,
    step: 1,
    columns: 2,
    rows: 1,
    cells: [0, 1],
    wind: [
      [0, 25, 55],
      [0, 0, 0],
    ],
    rain: [
      [0, 0, 0],
      [0, 1.5, 0],
    ],
    snow: [
      [0, 0, 0],
      [0, 0, 0],
    ],
  }
  const field = () =>
    new HeatField(
      grid,
      LIGHT,
      [
        [
          [-100, 39],
          [-99, 39],
        ],
      ],
      { width: 0, height: 0 } as HTMLCanvasElement,
    )
  const at = (time: string) => Date.parse(`2027-01-02T${time}:00Z`)

  it('reads wind on the hour and blends between hours', () => {
    expect(field().scoresAt(at('15:00'), 'wind')[0]).toBe(1)
    expect(field().scoresAt(at('14:30'), 'wind')[0]).toBeCloseTo(0.5)
  })

  it('places rain in the middle of the hour it fell in', () => {
    expect(Math.floor(field().scoresAt(at('14:30'), 'rain')[1])).toBe(4)
  })

  it('shows the worst condition on the risk layer', () => {
    const scores = field().scoresAt(at('16:00'), 'risk')
    expect(Math.floor(scores[0])).toBe(4)
  })

  it('covers the grid cells, edge to edge', () => {
    const [northWest, northEast] = field().corners
    expect(northWest[0]).toBe(-100.5)
    expect(northEast[0]).toBe(-98.5)
  })
})

const route = {
  miles: 100,
  seconds: 7200,
  line: [
    [0, 0],
    [1, 0],
    [1, 2],
  ],
  line_seconds: [0, 3600, 7200],
  checkpoints: [
    { mile: 0, seconds: 0, risk: 0 },
    { mile: 50, seconds: 3600, risk: 3 },
    { mile: 100, seconds: 7200, risk: 3 },
  ] as Checkpoint[],
} as unknown as RouteOption

describe('route', () => {
  it('places the truck by time, and stops it at the destination', () => {
    expect(positionAt(route, 1800)).toEqual([0.5, 0])
    expect(positionAt(route, 5400)).toEqual([1, 1])
    expect(positionAt(route, 99_999)).toEqual([1, 2])
  })

  it('joins neighbouring stretches of the same level', () => {
    expect(bands(route, 'mile')).toEqual([
      { risk: 0, from: 0, to: 25 },
      { risk: 3, from: 25, to: 100 },
    ])
  })
})

describe('format', () => {
  it('writes durations and short stretches plainly', () => {
    expect([duration(600), duration(7200), duration(44_000)]).toEqual([
      '10 min',
      '2 h',
      '12 h 13 min',
    ])
    expect(riskMiles(0.4)).toBe('under 1 mi')
  })

  it('starts at the next full hour in the origin time zone', () => {
    expect(nextHourAt('America/Chicago', Date.parse('2027-01-02T14:20:00Z'))).toBe(
      '2027-01-02T09:00',
    )
  })
})
