// Test-only: the empty starting state filled with the sample tickets and documents,
// so tests have a busy console to work against.
import { createInitialState } from '../store/caseReducer'
import type { CaseState } from '../store/types'
import { SEED_DOCUMENTS } from './sampleStoredDocuments'
import { seedTickets, SEED_TICKETS } from './sampleTickets'

/** With `now`, the sample deadlines count from that time; otherwise from module load. */
export function sampleState(now?: Date): CaseState {
  return { ...createInitialState(), tickets: now ? seedTickets(now) : [...SEED_TICKETS], documents: [...SEED_DOCUMENTS] }
}
