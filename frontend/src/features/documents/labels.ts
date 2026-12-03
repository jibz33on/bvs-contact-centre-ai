// How document states look: one place for the colour and wording of each.
import type { OutcomeStatus } from '../../lib/documentChecks'
import type { SetStatus } from '../../lib/documentSets'
import type { AnalysedDocument } from '../../store/documentSelectors'
import type { DocumentType } from '../../store/types'
import type { IconName } from '../../ui/Icon'
import type { Tone } from '../../ui/Pill'

export const OUTCOME_TONE: Record<OutcomeStatus, Tone> = { passed: 'ok', review: 'warn', rejected: 'bad' }

export const SET_TONE: Record<SetStatus, Tone> = {
  approved: 'ok',
  ready: 'accent',
  'needs-review': 'warn',
  'waiting-on-customer': 'neutral',
}

export const TYPE_ICON: Record<DocumentType, IconName> = {
  Passport: 'passport',
  'Visa copy': 'documents',
  'Emirates ID': 'idCard',
}

/** The label shown for a document: a staff decision wins over the automatic outcome. */
export function documentState(item: AnalysedDocument): { label: string; tone: Tone } {
  if (item.doc.decision === 'approved') return { label: 'Approved by staff', tone: 'ok' }
  if (item.doc.decision === 'replacement-requested') return { label: 'Replacement requested', tone: 'neutral' }
  return { label: item.outcome.label, tone: OUTCOME_TONE[item.outcome.status] }
}
