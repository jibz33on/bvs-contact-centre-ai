import { useState } from 'react'

/** Today's date, read once when the component mounts, so renders stay pure. */
export function useToday(): Date {
  const [today] = useState(() => new Date())
  return today
}
