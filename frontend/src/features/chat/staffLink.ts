import type { Chip } from '../../store/types'

/** After an upload, a button straight to that document on the staff Documents page. It
 *  lives inside the chat because on a phone the chat covers the page (and the pop-up). */
export function withStaffLink(chips: Chip[], documentId: string | undefined): Chip[] {
  if (!documentId) return chips
  return [...chips, { label: 'View in staff console', to: `/staff/documents/${documentId}` }]
}
