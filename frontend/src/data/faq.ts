// Sample FAQ for the demo. Wording and figures are illustrative, not real prices or rules.
// The real knowledge base replaces this file later; the shape stays the same.

export interface FaqEntry {
  id: string
  title: string
  /** Words or phrases that suggest this entry. Multi-word phrases count double. */
  keywords: readonly string[]
  answer: string
}

export const FAQ: readonly FaqEntry[] = [
  {
    id: 'emirates-id-renewal',
    title: 'Emirates ID renewal',
    keywords: ['emirates id', 'eid', 'renew', 'renewal', 'biometric'],
    answer:
      'To renew an Emirates ID, upload your passport, visa and a photo, then book a biometrics slot. Processing usually takes about 5 working days.',
  },
  {
    id: 'degree-attestation',
    title: 'Degree attestation',
    keywords: ['degree', 'attest', 'certificate', 'university', 'diploma', 'transcript'],
    answer:
      'For degree attestation, bring the original degree certificate, a copy of your passport and the university transcript. It usually takes 3 to 5 working days after we receive the originals.',
  },
  {
    id: 'fees',
    title: 'Fees',
    keywords: ['fee', 'fees', 'cost', 'price', 'how much', 'charge'],
    answer:
      'Sample fees: visit visa AED 350, residence visa AED 1,100, document attestation AED 150 per document. Your exact fee is shown before you pay.',
  },
  {
    id: 'opening-hours',
    title: 'Opening hours',
    keywords: ['opening hours', 'hours', 'open', 'close', 'closing', 'timing'],
    answer: 'Service centres are open Monday to Saturday, 8:00 to 20:00. This chat is available 24/7.',
  },
  {
    id: 'visit-visa-documents',
    title: 'Visit visa documents',
    keywords: ['visit visa', 'tourist', 'documents for a visit', 'sponsor'],
    answer:
      'A visit visa needs a passport valid for at least 6 months, a recent photo and a return ticket. Some nationalities also need a sponsor letter.',
  },
]
