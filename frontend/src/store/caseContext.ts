import { createContext, useContext, type Dispatch } from 'react'
import type { CaseAction, CaseState } from './types'

export interface CaseContextValue {
  state: CaseState
  dispatch: Dispatch<CaseAction>
}

export const CaseContext = createContext<CaseContextValue | null>(null)

/** The shared demo state. Customer and staff pages read the same data. */
export function useCase(): CaseContextValue {
  const value = useContext(CaseContext)
  if (!value) throw new Error('useCase must be used inside <CaseProvider>')
  return value
}
