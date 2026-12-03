// Document views built from the stored references plus the sample scans.
// Check results are recalculated, never stored, so they can't go stale.
import { SAMPLE_DOCUMENTS } from '../data/sampleDocuments'
import { checkDocument, type Check, type DocumentOutcome } from '../lib/documentChecks'
import { crossCheck, latestByType, summariseSet, type CrossCheck, type SetSummary } from '../lib/documentSets'
import { allApplications } from './selectors'
import type { CaseState, ExtractedDocument, StoredDocument, Ticket } from './types'

export interface AnalysedDocument {
  doc: StoredDocument
  scan: ExtractedDocument
  checks: Check[]
  outcome: DocumentOutcome
}

export interface DocumentGroup {
  key: string
  customer: string
  ref?: string
  /** Only set when that ticket really exists. */
  ticketId?: string
  /** All documents, newest first. */
  docs: AnalysedDocument[]
  /** The newest document of each type: what the set is judged on. */
  latest: AnalysedDocument[]
  cross: CrossCheck[]
  summary: SetSummary
}

export function analyseDocuments(state: CaseState, today: Date): AnalysedDocument[] {
  const applications = allApplications(state)
  return state.documents.flatMap((doc) => {
    const sample = SAMPLE_DOCUMENTS[doc.sampleId]
    if (!sample) return []
    const expectedName = doc.ref ? applications[doc.ref]?.name : undefined
    const { checks, outcome } = checkDocument(sample.scan, { today, expectedName, ref: doc.ref })
    return [{ doc, scan: sample.scan, checks, outcome }]
  })
}

const NEEDS_ATTENTION_FIRST: Record<SetSummary['status'], number> = {
  'needs-review': 0,
  ready: 1,
  'waiting-on-customer': 2,
  approved: 3,
}

export function documentGroups(state: CaseState, today: Date): DocumentGroup[] {
  const byKey = new Map<string, AnalysedDocument[]>()
  for (const item of analyseDocuments(state, today)) {
    const key = item.doc.ref ?? item.doc.customer
    byKey.set(key, [...(byKey.get(key) ?? []), item])
  }

  const groups = [...byKey.entries()].map(([key, docs]): DocumentGroup => {
    const first = docs[0].doc
    const latest = latestByType(docs)
    const cross = crossCheck(latest)
    const setDocs = latest.map((d) => ({ id: d.doc.id, scan: d.scan, outcome: d.outcome, decision: d.doc.decision }))
    return {
      key,
      customer: first.customer,
      ref: first.ref,
      ticketId: linkedTicket(state, docs),
      docs,
      latest,
      cross,
      summary: summariseSet(setDocs, cross, first.customer),
    }
  })
  return groups.sort((a, b) => NEEDS_ATTENTION_FIRST[a.summary.status] - NEEDS_ATTENTION_FIRST[b.summary.status])
}

function linkedTicket(state: CaseState, docs: AnalysedDocument[]): string | undefined {
  const exists = (id?: string) => (id && state.tickets.some((t) => t.id === id) ? id : undefined)
  const direct = docs.map((d) => exists(d.doc.ticketId)).find(Boolean)
  const ref = docs[0].doc.ref
  return direct ?? (ref ? state.tickets.find((t) => t.ref === ref)?.id : undefined)
}

export function groupForTicket(state: CaseState, ticket: Ticket, today: Date): DocumentGroup | undefined {
  return documentGroups(state, today).find((g) => g.ticketId === ticket.id || (ticket.ref && g.ref === ticket.ref))
}

export function documentsNeedingReview(state: CaseState, today: Date): number {
  return documentGroups(state, today).filter((g) => g.summary.status === 'needs-review').length
}
