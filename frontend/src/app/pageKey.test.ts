import { describe, expect, it } from 'vitest'
import { pageKey } from './pageKey'

describe('pageKey', () => {
  it('treats each document in the documents page as the same page', () => {
    expect(pageKey('/staff/documents/d-maria')).toBe(pageKey('/staff/documents'))
  })

  it('treats a ticket and the ticket list as different pages', () => {
    expect(pageKey('/staff/tickets/1042')).not.toBe(pageKey('/staff/tickets'))
  })

  it('ignores a trailing slash', () => {
    expect(pageKey('/staff/dashboard/')).toBe('/staff/dashboard')
  })
})
