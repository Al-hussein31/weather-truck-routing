import { memo } from 'react'
import { clock, duration, miles } from '../lib/format'
import type { Plan } from '../lib/types'

interface Props {
  plan: Plan
  onSelect: (id: string) => void
}

/** The answer, set like the guide sign over a highway. Amber when no route is safe. */
export const Recommendation = memo(function Recommendation({ plan, onSelect }: Props) {
  const { route_id: id, safe, reason } = plan.recommendation
  const route = plan.routes.find((option) => option.id === id)!
  const arrival = route.checkpoints.at(-1)!
  return (
    <section className="answer" aria-label="Recommended route">
      <button className={safe ? 'sign' : 'sign sign-warning'} onClick={() => onSelect(id)}>
        <span className="sign-lead">
          {safe ? `Take route ${id}` : 'No safe route at this time'}
        </span>
        <span className="sign-road">{route.name}</span>
        <span className="sign-facts">
          <span>{duration(route.seconds)}</span>
          <span>{miles(route.miles)}</span>
          <span>Arrives {clock(arrival.eta, arrival.timezone)}</span>
        </span>
      </button>
      <p>{reason}</p>
    </section>
  )
})
