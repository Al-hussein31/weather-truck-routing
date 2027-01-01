import { memo, useEffect, useRef } from 'react'
import { clock } from '../lib/format'
import { LEVEL_COLORS, LEVELS } from '../lib/risk'
import type { RouteOption } from '../lib/types'

interface Props {
  route: RouteOption
  focus: number | null
  onFocus: (index: number) => void
}

/** Every checkpoint with its ETA and weather. A row and its map point select each other. */
export const CheckpointTable = memo(function CheckpointTable({ route, focus, onFocus }: Props) {
  const focused = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    focused.current?.scrollIntoView({ block: 'nearest' })
  }, [focus])

  return (
    <section aria-labelledby="checkpoints-title">
      <h2 id="checkpoints-title">Checkpoints on route {route.id}</h2>
      <div className="table-scroll" tabIndex={0} role="group" aria-labelledby="checkpoints-title">
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">Local ETA</th>
              <th scope="col">Wind, mph</th>
              <th scope="col">Rain, in/h</th>
              <th scope="col">Snow, in/h</th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((checkpoint, i) => (
              <tr
                key={checkpoint.mile}
                ref={i === focus ? focused : undefined}
                className={i === focus ? 'focused' : undefined}
                onClick={() => onFocus(i)}
              >
                <td>
                  <button aria-label={`Show mile ${Math.round(checkpoint.mile)} on the map`}>
                    {Math.round(checkpoint.mile)}
                  </button>
                </td>
                <td>{clock(checkpoint.eta, checkpoint.timezone, false)}</td>
                <td>{Math.round(checkpoint.wind)}</td>
                <td>{checkpoint.rain ? checkpoint.rain.toFixed(2) : '0'}</td>
                <td>{checkpoint.snow ? checkpoint.snow.toFixed(2) : '0'}</td>
                <td>
                  <span className="risk-miles">
                    <i style={{ background: LEVEL_COLORS[checkpoint.risk] }} />
                    {LEVELS[checkpoint.risk]}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
})
