import { memo } from 'react'
import { duration, miles, riskMiles } from '../lib/format'
import { LEVEL_COLORS, LEVELS } from '../lib/risk'
import type { RouteOption } from '../lib/types'
import { Ribbon } from './Ribbon'

interface Props {
  routes: RouteOption[]
  selectedId: string
  onSelect: (id: string) => void
}

/** The options, best first, with the numbers the recommendation is based on. */
export const RouteList = memo(function RouteList({ routes, selectedId, onSelect }: Props) {
  const longest = Math.max(...routes.map((route) => route.miles))
  return (
    <section aria-labelledby="routes-title">
      <h2 id="routes-title">Routes, best first</h2>
      <ul className="routes">
        {routes.map((route) => (
          <li key={route.id}>
            <button
              className="route"
              aria-pressed={route.id === selectedId}
              onClick={() => onSelect(route.id)}
            >
              <span className="letter">{route.id}</span>
              <span className="route-name">{route.name}</span>
              <span className="route-time">{duration(route.seconds)}</span>
              <Ribbon route={route} unit="mile" full={longest} />
              <span className="route-risk">
                <RiskMiles route={route} />
              </span>
              <span className="route-length">{miles(route.miles)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
})

/** Miles at each level that matters, worst first. Low miles need no attention. */
function RiskMiles({ route }: { route: RouteOption }) {
  const raised = [4, 3, 2, 1].filter((level) => route.miles_by_risk[level] > 0)
  if (!raised.length) return <span>Low risk all the way</span>
  return (
    <>
      {raised.map((level) => (
        <span key={level} className="risk-miles">
          <i style={{ background: LEVEL_COLORS[level] }} />
          {LEVELS[level]} {riskMiles(route.miles_by_risk[level])}
        </span>
      ))}
      <span>Average risk {route.average_risk.toFixed(2)} of 4</span>
    </>
  )
}
