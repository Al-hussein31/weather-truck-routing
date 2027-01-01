import { useEffect, useEffectEvent, useState } from 'react'
import { clock, duration, hourOnly, weekday } from '../lib/format'
import type { HeatLayer } from '../lib/heat'
import { LEVEL_COLORS, LEVELS } from '../lib/risk'
import type { Plan, RouteOption } from '../lib/types'
import type { Status } from '../useTrip'
import { Ribbon } from './Ribbon'

interface Props {
  plan: Plan
  route: RouteOption
  hour: number
  layer: HeatLayer
  heatStatus: Status
  onHour: (hour: number) => void
  onLayer: (layer: HeatLayer) => void
}

const HOURS = 48
const HOUR_MS = 3_600_000
const PLAY_HOURS_PER_SECOND = 4
const TICKS = [0, 6, 12, 18, 24, 30, 36, 42, 48]
const LAYERS: [HeatLayer, string][] = [
  ['risk', 'Worst of all'],
  ['wind', 'Wind'],
  ['rain', 'Rain'],
  ['snow', 'Snow'],
]

/**
 * The forecast slider. The strip under it is the selected route by time, so the
 * handle always sits over the weather the truck is meeting at that moment.
 */
export function Timeline(props: Props) {
  const { plan, route, hour, layer, heatStatus, onHour, onLayer } = props
  const [playing, setPlaying] = useState(false)
  const departure = Date.parse(plan.departure)
  const now = departure + hour * HOUR_MS
  const arrived = hour * 3600 >= route.seconds

  const advance = useEffectEvent((elapsedMs: number) => {
    const next = hour + (elapsedMs / 1000) * PLAY_HOURS_PER_SECOND
    onHour(Math.min(next, HOURS))
    if (next >= HOURS) setPlaying(false)
  })

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(time) {
      advance(time - last)
      last = time
      frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing])

  return (
    <section className="timeline" aria-label="Forecast time">
      <div className="timeline-top">
        <button
          className="play"
          aria-label={playing ? 'Pause' : 'Play the 48-hour forecast'}
          onClick={() => {
            if (!playing && hour >= HOURS) onHour(0)
            setPlaying(!playing)
          }}
        >
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <path d={playing ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M4 1.5l10 6.5-10 6.5z'} />
          </svg>
        </button>
        <p className="moment">
          <strong>{clock(now, plan.timezone)}</strong>
          <span>
            {hour < 0.05
              ? 'Departure'
              : `${duration(hour * 3600)} after departure${arrived ? ', truck has arrived' : ''}`}
          </span>
        </p>
        <fieldset className="choices layers">
          <legend className="hidden">Weather shown on the map</legend>
          {LAYERS.map(([value, label]) => (
            <label key={value}>
              <input
                type="radio"
                name="layer"
                checked={layer === value}
                onChange={() => onLayer(value)}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </div>
      <div className="track">
        <input
          type="range"
          min={0}
          max={HOURS}
          step={0.05}
          value={hour}
          aria-label="Hours after departure"
          aria-valuetext={`${clock(now, plan.timezone)}, ${Math.round(hour)} hours after departure`}
          onKeyDown={(event) => {
            const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key]
            if (!step) return
            event.preventDefault()
            onHour(Math.min(Math.max(Math.round(hour) + step, 0), HOURS))
          }}
          onChange={(event) => {
            setPlaying(false)
            onHour(Number(event.target.value))
          }}
        />
        <div className="track-scale">
          <Ribbon route={route} unit="seconds" full={HOURS * 3600} />
          <ol className="ticks" aria-hidden="true">
            {TICKS.map((tick) => {
              const time = departure + tick * HOUR_MS
              return (
                <li key={tick} style={{ left: `${(tick / HOURS) * 100}%` }}>
                  {tick % 24 === 0 ? `${weekday(time, plan.timezone)} ` : ''}
                  {hourOnly(time, plan.timezone)}
                </li>
              )
            })}
          </ol>
        </div>
      </div>
      <div className="legend">
        {LEVELS.map((name, level) => (
          <span key={name} className="risk-miles">
            <i style={{ background: LEVEL_COLORS[level] }} />
            {name}
          </span>
        ))}
        <span className="heat-status" role="status">
          {heatStatus === 'loading' && 'Loading the heatmap'}
          {heatStatus === 'waiting' && 'Heatmap waiting for the weather service, up to a minute'}
          {heatStatus === 'error' && "The heatmap didn't load. The routes above are complete."}
        </span>
      </div>
    </section>
  )
}
