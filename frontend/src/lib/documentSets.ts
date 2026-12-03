// Looks at all of one customer's documents together: do they agree with each
// other, and what is the state of the whole set?
import type { DocumentDecision, DocumentType, ExtractedDocument } from '../store/types'
import type { DocumentOutcome } from './documentChecks'

export interface SetDocument {
  id: string
  scan: ExtractedDocument
  outcome: DocumentOutcome
  decision?: DocumentDecision
}

export interface CrossCheck {
  /** null means "not enough documents to compare". */
  ok: boolean | null
  text: string
  fix?: string
}

export type SetStatus = 'approved' | 'ready' | 'needs-review' | 'waiting-on-customer'

export interface SetSummary {
  status: SetStatus
  label: string
  nextAction: string
}

export const DOCUMENT_TYPES: readonly DocumentType[] = ['Passport', 'Visa copy', 'Emirates ID']

/** Newest first in, newest of each type out. Older copies are kept but not judged. */
export function latestByType<T extends { scan: ExtractedDocument }>(docs: readonly T[]): T[] {
  return DOCUMENT_TYPES.flatMap((type) => docs.find((d) => d.scan.type === type) ?? [])
}

const field = (doc: { scan: ExtractedDocument } | undefined, key: 'name' | 'documentNumber' | 'passportNumber' | 'nationality') =>
  doc?.scan.fields[key]?.value ?? null

export function crossCheck(docs: ReadonlyArray<{ scan: ExtractedDocument }>): CrossCheck[] {
  if (docs.length < 2) return [{ ok: null, text: 'Send a second document to compare them with each other' }]
  const of = (type: DocumentType) => docs.find((d) => d.scan.type === type)
  const passport = of('Passport')
  const visa = of('Visa copy')
  const eid = of('Emirates ID')
  const names = [...new Set(docs.map((d) => field(d, 'name')).filter((n): n is string => Boolean(n)))]

  const results: CrossCheck[] = [
    names.length <= 1
      ? { ok: true, text: `Name is the same on all ${docs.length} documents` }
      : { ok: false, text: `Name differs between documents: ${names.join(' vs ')}`, fix: 'Confirm the correct name with the customer' },
  ]
  const passportNumber = field(passport, 'documentNumber')
  const visaPassport = field(visa, 'passportNumber')
  if (passportNumber && visaPassport) {
    results.push(
      visaPassport === passportNumber
        ? { ok: true, text: `Visa belongs to this passport (${passportNumber})` }
        : {
            ok: false,
            text: `Visa lists passport ${visaPassport}, but the passport sent is ${passportNumber}`,
            fix: 'Ask which passport the visa was issued for',
          },
    )
  }
  const nationality = field(passport, 'nationality')
  const eidNationality = field(eid, 'nationality')
  if (nationality && eidNationality) {
    results.push(
      nationality === eidNationality
        ? { ok: true, text: `Nationality matches on passport and Emirates ID (${nationality})` }
        : { ok: false, text: 'Nationality differs between passport and Emirates ID', fix: 'Confirm nationality with the customer' },
    )
  }
  return results
}

/** One status for the whole set, with the single next action that moves it forward. */
export function summariseSet(docs: readonly SetDocument[], cross: readonly CrossCheck[], customer: string): SetSummary {
  const replacement = docs.find((d) => d.decision === 'replacement-requested')
  if (replacement) {
    return {
      status: 'waiting-on-customer',
      label: 'Awaiting replacement',
      nextAction: `${customer} to send a new ${replacement.scan.type.toLowerCase()}`,
    }
  }

  const undecided = docs.filter((d) => !d.decision)
  const problemDoc = undecided.find((d) => d.outcome.status !== 'passed')
  const problemCross = undecided.length > 0 ? cross.find((c) => c.ok === false) : undefined
  if (problemDoc || problemCross) {
    const fix = problemDoc?.outcome.fix ?? problemCross?.fix ?? 'Review the documents'
    return { status: 'needs-review', label: 'Needs review', nextAction: fix }
  }

  if (undecided.length === 0) return { status: 'approved', label: 'Approved', nextAction: 'None' }
  return { status: 'ready', label: 'Ready for approval', nextAction: 'Approve the documents' }
}
