import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { StaffDocument } from '../../lib/staffApi'
import { UploadDetail } from './UploadDetail'

const unreadable: StaffDocument = {
    id: 'synthetic-upload',
    document: 'Passport',
    customer: 'Synthetic Visitor',
    ref: null,
    walkIn: true,
    files: 1,
    images: [],
    receivedAt: '2026-12-05T08:00:00Z',
    status: 'unreadable',
    statusLabel: 'Unreadable',
    needsPerson: true,
    reason: "Some details couldn't be read: date of birth, expiry date.",
    nextStep: 'The customer was asked for a clearer photo.',
    read: null,
    evidence: null,
    checkId: null,
    checkedBy: null,
    ticket: '42',
  }

describe('walk-in passport review', () => {
  it('links staff directly to the ticket for an unreadable upload', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <UploadDetail doc={unreadable} />
      </MemoryRouter>,
    )

    expect(html).toContain('Act on <a href="/staff/tickets/42"')
    expect(html).toContain('>ticket #42</a>')
    expect(html).toContain('date of birth, expiry date.')
    expect(html).toContain(unreadable.nextStep)
  })


  it('shows covered fields as Blank and unreadable fields as Unreadable', () => {
    const doc: StaffDocument = {
      ...unreadable,
      status: 'problem',
      statusLabel: 'Needs a person',
      read: {
        fullName: null,
        passportNumber: null,
        nationality: 'New Zealand',
        dateOfBirth: null,
        expiryDate: null,
      },
      evidence: {
        mrz: 'not_found',
        fields: {},
        confidence: {},
        visibility: { passport_number: 'covered', date_of_birth: 'unreadable', mrz: 'covered' },
      },
    }
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <UploadDetail doc={doc} />
      </MemoryRouter>,
    )

    expect(html).toContain('<dt>Passport number</dt><dd>Blank</dd>')
    expect(html).toContain('<dt>Date of birth</dt><dd>Unreadable</dd>')
    expect(html).toContain('<dt>Nationality</dt><dd>New Zealand</dd>')
    expect(html).toContain('The passport code is covered.')
  })
})
