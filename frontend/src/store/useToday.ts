import { useEffect, useState } from 'react'

const MINUTE_MS = 60_000

/** Today's date, read once when the component mounts, so renders stay pure. */
export function useToday(): Date {
  const [today] = useState(() => new Date())
  return today
}

/** The current time, refreshed every minute so deadlines count down on screen. */
export function useNow(): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), MINUTE_MS)
    return () => clearInterval(timer)
  }, [])
  return now
}
