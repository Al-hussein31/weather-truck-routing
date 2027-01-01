import { memo, useState } from 'react'
import { searchPlaces } from '../lib/api'
import { nextHourAt } from '../lib/format'
import type { Place, TripRequest } from '../lib/types'
import { PlaceInput } from './PlaceInput'

interface Props {
  busy: boolean
  onSubmit: (trip: TripRequest) => void
}

interface Stop {
  text: string
  place: Place | null
}

const INTERVALS = [10, 25, 50]
const EXAMPLES: [string, string][] = [
  ['Chicago, Illinois', 'Denver, Colorado'],
  ['Dallas, Texas', 'Atlanta, Georgia'],
  ['Los Angeles, California', 'Albuquerque, New Mexico'],
]
const NO_STOP: Stop = { text: '', place: null }

/** The place picked from the list, or the best match for what was typed. */
async function resolve(stop: Stop): Promise<Place> {
  if (stop.place) return stop.place
  if (!stop.text.trim()) throw new Error('Enter a city or address.')
  const [match] = await searchPlaces(stop.text)
  if (!match) throw new Error('No match in the US, Canada or Mexico. Check the spelling.')
  return match
}

export const TripForm = memo(function TripForm({ busy, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Stop>(NO_STOP)
  const [destination, setDestination] = useState<Stop>(NO_STOP)
  // Empty until the driver sets it: then it means "the next full hour at the origin".
  const [departure, setDeparture] = useState('')
  const [load, setLoad] = useState('42000')
  const [interval, setInterval] = useState(25)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone
  const shownDeparture = departure || nextHourAt(origin.place?.timezone ?? localZone)

  const plan = async (from: Stop, to: Stop) => {
    const [start, end] = await Promise.allSettled([resolve(from), resolve(to)])
    const problems: Record<string, string> = {}
    if (start.status === 'rejected') problems.origin = start.reason.message
    if (end.status === 'rejected') problems.destination = end.reason.message
    const loadLb = Number(load)
    if (!load.trim() || !(loadLb >= 0 && loadLb <= 80_000)) {
      problems.load = 'Enter a weight from 0 to 80,000 lb.'
    }
    setErrors(problems)
    if (start.status === 'rejected' || end.status === 'rejected' || problems.load) return

    setOrigin({ text: start.value.label, place: start.value })
    setDestination({ text: end.value.label, place: end.value })
    onSubmit({
      origin: start.value,
      destination: end.value,
      departure: departure || nextHourAt(start.value.timezone),
      loadLb,
      intervalMiles: interval,
    })
  }

  return (
    <form
      className="trip"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        void plan(origin, destination)
      }}
    >
      <PlaceInput
        label="From"
        text={origin.text}
        invalid={errors.origin}
        onText={(text) => setOrigin({ text, place: null })}
        onPick={(place) => setOrigin({ text: place.label, place })}
      />
      <PlaceInput
        label="To"
        text={destination.text}
        invalid={errors.destination}
        onText={(text) => setDestination({ text, place: null })}
        onPick={(place) => setDestination({ text: place.label, place })}
      />
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Leaves, origin time</label>
          <input
            id="departure"
            type="datetime-local"
            value={shownDeparture}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load, lb</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={80_000}
            step={500}
            value={load}
            aria-invalid={Boolean(errors.load)}
            aria-describedby={errors.load ? 'load-error' : undefined}
            onChange={(event) => setLoad(event.target.value)}
          />
          {errors.load && (
            <p className="field-error" id="load-error">
              {errors.load}
            </p>
          )}
        </div>
      </div>
      <fieldset className="choices">
        <legend>Check the weather every</legend>
        {INTERVALS.map((miles) => (
          <label key={miles}>
            <input
              type="radio"
              name="interval"
              checked={interval === miles}
              onChange={() => setInterval(miles)}
            />
            <span>{miles} miles</span>
          </label>
        ))}
      </fieldset>
      <button className="primary" type="submit" disabled={busy}>
        {busy ? 'Comparing routes' : 'Compare routes'}
      </button>
      {!origin.text && !destination.text && (
        <p className="examples">
          Or try
          {EXAMPLES.map(([from, to]) => (
            <button
              key={from}
              type="button"
              onClick={() => {
                const [start, end] = [from, to].map((text) => ({ text, place: null }))
                setOrigin(start)
                setDestination(end)
                void plan(start, end)
              }}
            >
              {from.split(',')[0]} to {to.split(',')[0]}
            </button>
          ))}
        </p>
      )}
    </form>
  )
})
