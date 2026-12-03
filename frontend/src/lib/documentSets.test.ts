import { describe, expect, it } from 'vitest'
import { SAMPLE_DOCUMENTS } from '../data/sampleDocuments'
import type { DocumentDecision } from '../store/types'
import { checkDocument } from './documentChecks'
import { crossCheck, latestByType, summariseSet, type SetDocument } from './documentSets'

const TODAY = new Date('2026-12-03')

function doc(sampleId: string, decision?: DocumentDecision, id = sampleId): SetDocument {
  const scan = SAMPLE_DOCUMENTS[sampleId].scan
  return { id, scan, outcome: checkDocument(scan, { today: TODAY }).outcome, decision }
}

describe('crossCheck', () => {
  it('confirms a consistent set', () => {
    const results = crossCheck([doc('aisha-passport'), doc('aisha-visa'), doc('aisha-eid')])

    expect(results.every((r) => r.ok)).toBe(true)
    expect(results.map((r) => r.text)).toEqual([
      'Name is the same on all 3 documents',
      'Visa belongs to this passport (U12345678)',
      'Nationality matches on passport and Emirates ID (UTO)',
    ])
  })

  it('catches a visa issued for a different passport, and says what to do', () => {
    const [, visaCheck] = crossCheck([doc('noah-passport'), doc('noah-visa'), doc('noah-eid')])

    expect(visaCheck).toEqual({
      ok: false,
      text: 'Visa lists passport U44820199, but the passport sent is U44820193',
      fix: 'Ask which passport the visa was issued for',
    })
  })

  it('needs two documents before it can compare anything', () => {
    expect(crossCheck([doc('aisha-passport')])).toEqual([
      { ok: null, text: 'Send a second document to compare them with each other' },
    ])
  })
})

describe('latestByType', () => {
  it('keeps only the newest document of each type', () => {
    const newest = doc('aisha-passport', undefined, 'new')
    const older = doc('aisha-old-passport', undefined, 'old')

    expect(latestByType([newest, older]).map((d) => d.id)).toEqual(['new'])
  })
})

describe('summariseSet', () => {
  it('puts a set with a failed cross-check into review with the corrective action', () => {
    const docs = [doc('noah-passport'), doc('noah-visa'), doc('noah-eid')]

    expect(summariseSet(docs, crossCheck(docs), 'Noah Reyes')).toMatchObject({
      status: 'needs-review',
      nextAction: 'Ask which passport the visa was issued for',
    })
  })

  it('shows "awaiting replacement", not green, after staff ask for a new document', () => {
    const docs = [doc('maria-passport', 'replacement-requested')]

    expect(summariseSet(docs, crossCheck(docs), 'Maria Santos')).toMatchObject({
      status: 'waiting-on-customer',
      label: 'Awaiting replacement',
      nextAction: 'Maria Santos to send a new passport',
    })
  })

  it('is ready for approval when every check passed but nobody approved yet', () => {
    const docs = [doc('aisha-passport'), doc('aisha-visa')]

    expect(summariseSet(docs, crossCheck(docs), 'Aisha Khan').status).toBe('ready')
  })

  it('is approved once staff approve every document', () => {
    const docs = [doc('aisha-passport', 'approved'), doc('aisha-visa', 'approved')]

    expect(summariseSet(docs, crossCheck(docs), 'Aisha Khan')).toMatchObject({ status: 'approved', nextAction: 'None' })
  })

  it('judges the set on the newest passport, so an old expired one does not block it', () => {
    const docs = latestByType([doc('aisha-passport', undefined, 'new'), doc('aisha-old-passport', undefined, 'old')])

    expect(summariseSet(docs, crossCheck(docs), 'Aisha Khan').status).toBe('ready')
  })
})
