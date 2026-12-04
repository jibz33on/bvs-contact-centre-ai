// Automatic checks on one document: is it complete, readable, in date and
// consistent with the application? These are consistency checks only; they
// cannot tell whether a document is genuine.
import type { DocumentType, ExtractedDocument, FieldKey } from '../store/types'
import { formatDate, isBefore } from './dates'
import { mrzProblems } from './mrz'

/** What a check looks at; used to group problems, e.g. rejection trends. */
export type CheckKind = 'unreadable' | 'mrz' | 'format' | 'expired' | 'name'

export interface Check {
  kind: CheckKind
  text: string
  ok: boolean
  /** A hard failure rejects the document; a soft one sends it to a person. */
  severity: 'hard' | 'soft'
  /** What staff should do when this check fails. */
  fix?: string
}

export type OutcomeStatus = 'passed' | 'review' | 'rejected'

export interface DocumentOutcome {
  status: OutcomeStatus
  /** The kind of the check that decided the outcome; absent when everything passed. */
  kind?: CheckKind
  label: string
  reason: string
  fix?: string
}

export interface DocumentResult {
  checks: Check[]
  outcome: DocumentOutcome
}

const NUMBER_LABEL: Record<DocumentType, string> = { Passport: 'Passport number', 'Visa copy': 'Visa number', 'Emirates ID': 'ID number' }

export function fieldLabel(type: DocumentType, key: FieldKey): string {
  const labels: Record<FieldKey, string> = {
    name: 'Name',
    documentNumber: NUMBER_LABEL[type],
    passportNumber: 'Passport number',
    nationality: 'Nationality',
    dateOfBirth: 'Date of birth',
    expiry: 'Expiry date',
    visaType: 'Visa type',
  }
  return labels[key]
}

const REQUIRED: Record<DocumentType, FieldKey[]> = {
  Passport: ['name', 'documentNumber', 'nationality', 'dateOfBirth', 'expiry'],
  'Visa copy': ['name', 'documentNumber', 'passportNumber', 'expiry'],
  'Emirates ID': ['name', 'documentNumber', 'nationality', 'expiry'],
}

const NUMBER_FORMAT: Record<DocumentType, RegExp> = {
  Passport: /^[A-Z0-9]{8,9}$/,
  'Visa copy': /^[A-Z]{2}-\d{4}-\d{6}$/,
  'Emirates ID': /^784-\d{4}-\d{7}-\d$/,
}

const sameName = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

export interface CheckOptions {
  today: Date
  /** The name on the application this document was sent for, if known. */
  expectedName?: string
  ref?: string
}

export function runChecks(doc: ExtractedDocument, { today, expectedName, ref }: CheckOptions): Check[] {
  const value = (key: FieldKey) => doc.fields[key]?.value ?? null
  const missing = REQUIRED[doc.type].filter((key) => !value(key))
  const checks: Check[] = [
    missing.length
      ? { kind: 'unreadable', ok: false, severity: 'soft', text: `Could not read: ${missing.map((k) => fieldLabel(doc.type, k)).join(', ')}`, fix: 'Ask for a clearer photo' }
      : { kind: 'unreadable', ok: true, severity: 'soft', text: 'All required fields read' },
  ]

  if (doc.mrz && missing.length === 0) {
    const problems = mrzProblems(doc.mrz[1])
    checks.push(
      problems.length
        ? { kind: 'mrz', ok: false, severity: 'soft', text: `MRZ check digit does not match the printed ${problems[0]}`, fix: 'Check the passport page by hand' }
        : { kind: 'mrz', ok: true, severity: 'soft', text: 'MRZ check digits valid' },
    )
  }

  const number = value('documentNumber')
  if (number && !doc.mrz) {
    const label = NUMBER_LABEL[doc.type]
    checks.push(
      NUMBER_FORMAT[doc.type].test(number)
        ? { kind: 'format', ok: true, severity: 'soft', text: `${label} format valid` }
        : { kind: 'format', ok: false, severity: 'soft', text: `${label} "${number}" is not in the expected format`, fix: 'Check the number by hand' },
    )
  }

  const expiry = value('expiry')
  if (expiry) {
    checks.push(
      isBefore(expiry, today)
        ? { kind: 'expired', ok: false, severity: 'hard', text: `Expired on ${formatDate(expiry)}`, fix: `Ask for a valid ${doc.type.toLowerCase()}` }
        : { kind: 'expired', ok: true, severity: 'hard', text: `Valid until ${formatDate(expiry)}` },
    )
  }

  const name = value('name')
  if (name && expectedName) {
    checks.push(
      sameName(name, expectedName)
        ? { kind: 'name', ok: true, severity: 'soft', text: `Name matches ${ref ?? 'the application'}` }
        : {
            kind: 'name',
            ok: false,
            severity: 'soft',
            text: `Name "${name}" differs from the application ("${expectedName}")`,
            fix: 'Confirm the correct name with the customer',
          },
    )
  }
  return checks
}

export function outcomeOf(checks: Check[]): DocumentOutcome {
  const hard = checks.find((c) => !c.ok && c.severity === 'hard')
  if (hard) return { status: 'rejected', kind: hard.kind, label: 'Rejected', reason: hard.text, fix: hard.fix }
  const soft = checks.find((c) => !c.ok)
  if (soft) return { status: 'review', kind: soft.kind, label: 'Needs review', reason: soft.text, fix: soft.fix }
  return { status: 'passed', label: 'Checks passed', reason: 'All automatic checks passed. Ready for staff approval.' }
}

export function checkDocument(doc: ExtractedDocument, options: CheckOptions): DocumentResult {
  const checks = runChecks(doc, options)
  return { checks, outcome: outcomeOf(checks) }
}
