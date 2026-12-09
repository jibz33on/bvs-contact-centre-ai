import { describe, expect, it } from 'vitest'
import { withStaffLink } from './staffLink'

const upload = { label: 'Upload passport', uploadDocument: 'passport' as const }

describe('withStaffLink', () => {
  it('adds a button to the uploaded document after the chat buttons', () => {
    expect(withStaffLink([upload], 'd1')).toEqual([
      upload,
      { label: 'View in staff console', to: '/staff/documents/d1' },
    ])
  })

  it('leaves the buttons alone when nothing was uploaded', () => {
    expect(withStaffLink([upload], undefined)).toEqual([upload])
  })
})
