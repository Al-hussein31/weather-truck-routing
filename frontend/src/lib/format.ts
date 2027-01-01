export function duration(seconds: number): string {
  const total = Math.round(seconds / 60)
  const hours = Math.floor(total / 60)
  const minutes = total % 60
  if (!hours) return `${minutes} min`
  return minutes ? `${hours} h ${minutes} min` : `${hours} h`
}

export const miles = (value: number) => `${Math.round(value).toLocaleString('en-US')} mi`

/** Miles at a risk level. A short stretch must never be rounded away to zero. */
export const riskMiles = (value: number) => (value > 0 && value < 1 ? 'under 1 mi' : miles(value))

/** "Sat 9:09 PM EST", in the local time of a place. */
export function clock(moment: string | number, timeZone: string, zone = true): string {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
    timeZoneName: zone ? 'short' : undefined,
  })
    .format(new Date(moment))
    .replace(',', '')
}

export const hourOnly = (moment: number, timeZone: string) =>
  new Intl.DateTimeFormat('en-US', { hour: 'numeric', timeZone }).format(new Date(moment))

export const weekday = (moment: number, timeZone: string) =>
  new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone }).format(new Date(moment))

/** The next full hour at a place, in the format a datetime-local input uses. */
export function nextHourAt(timeZone: string, now = Date.now()): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(new Date(now + 3_600_000))
  const get = (type: string) => parts.find((part) => part.type === type)?.value
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:00`
}
