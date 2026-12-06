import { useCallback, useEffect, useState } from 'react'

export const REFRESH_MS = 10_000

export interface Polled<T> {
  data: T | undefined
  /** A short message when the last load failed; earlier data stays on screen. */
  error: string | undefined
}

/** Loads now, then every 10 seconds while the tab is visible, and again on return. */
export function usePolling<T>(load: () => Promise<T>, intervalMs = REFRESH_MS): Polled<T> {
  const [state, setState] = useState<Polled<T>>({ data: undefined, error: undefined })

  const refresh = useCallback(async () => {
    try {
      const data = await load()
      setState({ data, error: undefined })
    } catch (error) {
      setState((before) => ({ ...before, error: error instanceof Error ? error.message : 'Unavailable' }))
    }
  }, [load])

  useEffect(() => {
    let timer: number | undefined
    const start = () => {
      window.clearInterval(timer)
      void refresh()
      timer = window.setInterval(() => void refresh(), intervalMs)
    }
    const onVisibility = () => (document.hidden ? window.clearInterval(timer) : start())
    if (!document.hidden) start()
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [refresh, intervalMs])

  return state
}
