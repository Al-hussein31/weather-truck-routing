import { bands, LEVEL_COLORS } from '../lib/risk'
import type { RouteOption } from '../lib/types'

interface Props {
  route: RouteOption
  unit: 'mile' | 'seconds'
  /** The distance or time that fills the full width. */
  full: number
}

/** A route as a strip, coloured by the risk at each stretch. */
export function Ribbon({ route, unit, full }: Props) {
  return (
    <svg className="ribbon" viewBox="0 0 1000 10" preserveAspectRatio="none" aria-hidden="true">
      {bands(route, unit)
        .filter((band) => band.from < full)
        .map((band) => (
          <rect
            key={band.from}
            x={(band.from / full) * 1000}
            width={((Math.min(band.to, full) - band.from) / full) * 1000}
            height="10"
            fill={LEVEL_COLORS[band.risk]}
          />
        ))}
    </svg>
  )
}
