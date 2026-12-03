// Documents already received when the demo starts, newest first.
// Each points at a synthetic sample in sampleDocuments.ts.
import type { StoredDocument } from '../store/types'
import { SAMPLE_DOCUMENTS } from './sampleDocuments'

type Seed = Omit<StoredDocument, 'fileName' | 'customer'>

const SEEDS: Seed[] = [
  { id: 'd-anika', sampleId: 'anika-passport', receivedAt: '11:40', source: 'Web upload' },
  { id: 'd-david', sampleId: 'david-passport', receivedAt: '11:20', source: 'Web upload' },
  { id: 'd-noah-eid', sampleId: 'noah-eid', receivedAt: '11:05', source: 'Web upload' },
  { id: 'd-noah-visa', sampleId: 'noah-visa', receivedAt: '11:05', source: 'Web upload' },
  { id: 'd-noah-passport', sampleId: 'noah-passport', receivedAt: '11:05', source: 'Web upload' },
  { id: 'd-maria', sampleId: 'maria-passport', ref: 'BVS-10177', ticketId: '1040', receivedAt: '10:30', source: 'Web upload' },
  { id: 'd-rahul', sampleId: 'rahul-visa', ref: 'BVS-10198', ticketId: '1041', receivedAt: '09:58', source: 'Chat' },
  { id: 'd-fatima', sampleId: 'fatima-eid', ref: 'BVS-10090', ticketId: '1037', receivedAt: '08:40', source: 'Chat' },
]

export const SEED_DOCUMENTS: readonly StoredDocument[] = SEEDS.map((seed) => ({
  ...seed,
  fileName: SAMPLE_DOCUMENTS[seed.sampleId].fileName,
  customer: SAMPLE_DOCUMENTS[seed.sampleId].owner,
}))
