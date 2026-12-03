import { useEffect, useMemo, useReducer, type ReactNode } from 'react'
import { CaseContext } from './caseContext'
import { caseReducer } from './caseReducer'
import { loadState, saveState } from './storage'

export function CaseProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(caseReducer, window.localStorage, loadState)

  useEffect(() => {
    saveState(window.localStorage, state)
  }, [state])

  const value = useMemo(() => ({ state, dispatch }), [state])
  return <CaseContext.Provider value={value}>{children}</CaseContext.Provider>
}
