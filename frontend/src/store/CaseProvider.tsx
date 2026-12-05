import { useCallback, useEffect, useMemo, useReducer, type ReactNode } from 'react'
import { CaseContext } from './caseContext'
import { caseReducer } from './caseReducer'
import { loadState, saveState } from './storage'
import { loadSharedTickets } from '../lib/ticketApi'
import type { CaseAction } from './types'

export function CaseProvider({ children }: { children: ReactNode }) {
  const [state, reduce] = useReducer(caseReducer, window.localStorage, loadState)

  const refresh = useCallback(async () => {
    try {
      const tickets = await loadSharedTickets()
      reduce({ type: 'sharedTicketsLoaded', tickets })
    } catch {
      // Keep the local demo usable while the shared API is unavailable.
    }
  }, [])

  const dispatch = useCallback((action: CaseAction) => {
    reduce(action)
    if (action.type === 'reset') void refresh()
  }, [refresh])

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 5000)
    return () => window.clearInterval(timer)
  }, [refresh])

  useEffect(() => {
    saveState(window.localStorage, state)
  }, [state])

  const value = useMemo(() => ({ state, dispatch }), [state, dispatch])
  return <CaseContext.Provider value={value}>{children}</CaseContext.Provider>
}
