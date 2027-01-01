import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { CheckpointTable } from './components/CheckpointTable'
import { Recommendation } from './components/Recommendation'
import { RouteList } from './components/RouteList'
import { Timeline } from './components/Timeline'
import { TripForm } from './components/TripForm'
import type { HeatLayer } from './lib/heat'
import type { TripRequest } from './lib/types'
import { useTrip } from './useTrip'

// The map is most of the code, so the form appears without waiting for it.
const RouteMap = lazy(() => import('./components/RouteMap'))

export function App() {
  const { status, error, plan, heat, heatStatus, planTrip } = useTrip()
  const [choice, setChoice] = useState<string | null>(null)
  const [focus, setFocus] = useState<number | null>(null)
  const [hour, setHour] = useState(0)
  const [layer, setLayer] = useState<HeatLayer>('risk')

  // Until the driver picks a route, the recommended one is shown.
  const selected = plan?.routes.find((route) => route.id === choice) ?? plan?.routes[0] ?? null

  // Bring the answer into view: beside the map on a desktop, the map itself on a phone.
  const answer = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!plan) return
    const phone = window.matchMedia('(max-width: 760px)').matches
    const target = phone ? stage.current : answer.current
    target?.scrollIntoView({ block: 'start' })
  }, [plan])

  const submit = useCallback(
    (trip: TripRequest) => {
      setChoice(null)
      setFocus(null)
      setHour(0)
      void planTrip(trip)
    },
    [planTrip],
  )
  const select = useCallback((id: string) => {
    setChoice(id)
    setFocus(null)
  }, [])

  return (
    <div className="app">
      <aside className="panel">
        <header className="brand">
          <img src="/icon.svg" alt="" width="30" height="30" />
          <h1>Clear Haul</h1>
        </header>
        <TripForm busy={status === 'loading' || status === 'waiting'} onSubmit={submit} />
        <div aria-live="polite">
          {status === 'loading' && (
            <p className="note">Finding three routes, and the weather your truck meets on each.</p>
          )}
          {status === 'waiting' && (
            <p className="note">
              The weather service limits lookups per minute. Your trip continues as soon as the next
              minute starts.
            </p>
          )}
          {status === 'error' && <p className="note note-error">{error}</p>}
        </div>
        {plan && selected && (
          <>
            <div ref={answer} className="answer-anchor">
              <Recommendation plan={plan} onSelect={select} />
            </div>
            <RouteList routes={plan.routes} selectedId={selected.id} onSelect={select} />
            {plan.routes.length < 3 && (
              <p className="note">
                Only {plan.routes.length} practical routes exist for this trip.
              </p>
            )}
            {!plan.truck_routing && (
              <p className="note">
                These roads and times come from a car router, because the truck router couldn't
                answer for this trip. Check bridge heights and truck restrictions before you go.
              </p>
            )}
            <CheckpointTable route={selected} focus={focus} onFocus={setFocus} />
          </>
        )}
      </aside>
      <main className="stage" ref={stage}>
        <Suspense fallback={<div className="map" />}>
          <RouteMap
            plan={plan}
            selected={selected}
            heat={heat}
            hour={hour}
            layer={layer}
            focus={focus}
            onSelect={select}
            onFocus={setFocus}
          />
        </Suspense>
        {plan && selected && (
          <Timeline
            plan={plan}
            route={selected}
            hour={hour}
            layer={layer}
            heatStatus={heatStatus}
            onHour={setHour}
            onLayer={setLayer}
          />
        )}
      </main>
    </div>
  )
}
