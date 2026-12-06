import { createContext, useContext } from 'react'
import type { StaffDocument } from '../lib/staffApi'
import type { Polled } from './usePolling'

/** One shared poll of the staff documents for the whole staff console. */
export const StaffDocumentsContext = createContext<Polled<StaffDocument[]>>({ data: undefined, error: undefined })

export const useStaffDocuments = () => useContext(StaffDocumentsContext)
