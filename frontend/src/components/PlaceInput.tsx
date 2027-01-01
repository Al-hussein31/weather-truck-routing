import { useEffect, useId, useState } from 'react'
import { searchPlaces } from '../lib/api'
import type { Place } from '../lib/types'

interface Props {
  label: string
  text: string
  onText: (text: string) => void
  onPick: (place: Place) => void
  invalid?: string
}

const TYPING_PAUSE_MS = 220

/** A text box that suggests places as you type (an ARIA combobox). */
export function PlaceInput({ label, text, onText, onPick, invalid }: Props) {
  const id = useId()
  const [places, setPlaces] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)

  useEffect(() => {
    if (!open || text.trim().length < 2) return
    const request = new AbortController()
    const timer = setTimeout(() => {
      searchPlaces(text, request.signal)
        .then((found) => {
          setPlaces(found)
          setActive(0)
        })
        .catch(() => {}) // Submitting the form searches again and reports any problem.
    }, TYPING_PAUSE_MS)
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  }, [text, open])

  const shown = open && text.trim().length >= 2 ? places : []

  const pick = (place: Place) => {
    onPick(place)
    setOpen(false)
    setPlaces([])
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Escape') setOpen(false)
    if (!shown.length) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const move = event.key === 'ArrowDown' ? 1 : -1
      setActive((active + move + shown.length) % shown.length)
    }
    if (event.key === 'Enter') {
      event.preventDefault()
      pick(shown[active])
    }
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        placeholder="City or address"
        value={text}
        aria-expanded={shown.length > 0}
        aria-controls={`${id}-list`}
        aria-activedescendant={shown.length ? `${id}-${active}` : undefined}
        aria-invalid={Boolean(invalid)}
        aria-describedby={invalid ? `${id}-error` : undefined}
        onChange={(event) => {
          onText(event.target.value)
          setOpen(true)
        }}
        onKeyDown={onKeyDown}
        onBlur={() => setOpen(false)}
      />
      {shown.length > 0 && (
        <ul id={`${id}-list`} role="listbox" aria-label={`${label} suggestions`}>
          {shown.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => pick(place)}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {invalid && (
        <p className="field-error" id={`${id}-error`}>
          {invalid}
        </p>
      )}
    </div>
  )
}
