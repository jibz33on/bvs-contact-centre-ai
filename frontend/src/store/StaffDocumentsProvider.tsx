import type { ReactNode } from 'react'
import { loadStaffDocuments } from '../lib/staffApi'
import { StaffDocumentsContext } from './staffDocumentsContext'
import { usePolling } from './usePolling'

export function StaffDocumentsProvider({ children }: { children: ReactNode }) {
  const documents = usePolling(loadStaffDocuments)
  return <StaffDocumentsContext.Provider value={documents}>{children}</StaffDocumentsContext.Provider>
}
