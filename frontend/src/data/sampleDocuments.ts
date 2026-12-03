// Synthetic documents for the demo, shaped like an OCR result. All people,
// numbers and the "UTO" nationality (ICAO's fictional Utopia) are made up.
import { buildPassportMrz, type MrzPerson } from '../lib/mrz'
import type { ExtractedDocument, ExtractedField } from '../store/types'

export interface SampleDocument {
  id: string
  fileName: string
  owner: string
  scan: ExtractedDocument
}

const read = (value: string | null, confidence = 0.98): ExtractedField => ({ value, confidence })
const isoFromMrz = (yymmdd: string) => `${Number(yymmdd.slice(0, 2)) > 50 ? '19' : '20'}${yymmdd.slice(0, 2)}-${yymmdd.slice(2, 4)}-${yymmdd.slice(4, 6)}`
const title = (s: string) => s[0] + s.slice(1).toLowerCase()

function passport(person: MrzPerson, blurry = false): ExtractedDocument {
  const name = `${title(person.givenNames)} ${title(person.surname)}`
  return {
    type: 'Passport',
    typeConfidence: 0.99,
    mrz: buildPassportMrz(person),
    fields: {
      name: blurry ? read(null, 0.31) : read(name, 0.99),
      documentNumber: read(person.number, blurry ? 0.74 : 0.99),
      nationality: read(person.nationality, blurry ? 0.88 : 0.99),
      dateOfBirth: read(isoFromMrz(person.birth), blurry ? 0.69 : 0.98),
      expiry: blurry ? read(null, 0.22) : read(isoFromMrz(person.expiry), 0.98),
    },
  }
}

const visa = (name: string, number: string, passportNumber: string, visaType: string, expiry: string): ExtractedDocument => ({
  type: 'Visa copy',
  typeConfidence: 0.97,
  fields: {
    name: read(name, 0.96),
    documentNumber: read(number, 0.96),
    passportNumber: read(passportNumber, 0.95),
    visaType: read(visaType, 0.96),
    expiry: read(expiry, 0.96),
  },
})

const emiratesId = (name: string, number: string, expiry: string): ExtractedDocument => ({
  type: 'Emirates ID',
  typeConfidence: 0.97,
  fields: {
    name: read(name, 0.96),
    documentNumber: read(number, 0.96),
    nationality: read('UTO', 0.96),
    expiry: read(expiry, 0.96),
  },
})

const AISHA: MrzPerson = { surname: 'KHAN', givenNames: 'AISHA', number: 'U12345678', nationality: 'UTO', birth: '920314', sex: 'F', expiry: '310609' }
const NOAH: MrzPerson = { surname: 'REYES', givenNames: 'NOAH', number: 'U44820193', nationality: 'UTO', birth: '880721', sex: 'M', expiry: '300115' }

const LIST: SampleDocument[] = [
  { id: 'aisha-passport', fileName: 'passport-aisha.jpg', owner: 'Aisha Khan', scan: passport(AISHA) },
  {
    id: 'aisha-old-passport',
    fileName: 'old-passport-aisha.jpg',
    owner: 'Aisha Khan',
    scan: passport({ ...AISHA, number: 'U09876543', expiry: '240611' }),
  },
  { id: 'aisha-visa', fileName: 'visa-aisha.pdf', owner: 'Aisha Khan', scan: visa('Aisha Khan', 'RV-2025-310877', 'U12345678', 'Residence', '2027-01-14') },
  { id: 'aisha-eid', fileName: 'emirates-id-aisha.jpg', owner: 'Aisha Khan', scan: emiratesId('Aisha Khan', '784-1992-7654321-4', '2028-03-03') },
  {
    id: 'maria-passport',
    fileName: 'passport-maria.jpg',
    owner: 'Maria Santos',
    scan: passport({ surname: 'SANTOS', givenNames: 'MARIA', number: 'U90817263', nationality: 'UTO', birth: '850502', sex: 'F', expiry: '250820' }),
  },
  { id: 'rahul-visa', fileName: 'visa-rahul.pdf', owner: 'Rahul Menon', scan: visa('Rahul Menen', 'RV-2026-448120', 'U70112584', 'Employment', '2028-10-01') },
  { id: 'fatima-eid', fileName: 'emirates-id-fatima.jpg', owner: 'Fatima Noor', scan: emiratesId('Fatima Noor', '784-1990-1234567-1', '2029-02-14') },
  { id: 'noah-passport', fileName: 'passport-noah.jpg', owner: 'Noah Reyes', scan: passport(NOAH) },
  { id: 'noah-visa', fileName: 'visa-noah.pdf', owner: 'Noah Reyes', scan: visa('Noah Reyes', 'RV-2026-559301', 'U44820199', 'Visit', '2027-06-30') },
  { id: 'noah-eid', fileName: 'emirates-id-noah.jpg', owner: 'Noah Reyes', scan: emiratesId('Noah Reyes', '784-1988-5512903-2', '2029-09-19') },
  {
    id: 'david-passport',
    fileName: 'passport-david.jpg',
    owner: 'David Okafor',
    scan: passport({ surname: 'OKAFOR', givenNames: 'DAVID', number: 'U55120987', nationality: 'UTO', birth: '910930', sex: 'M', expiry: '290411', breakCheckDigit: true }),
  },
  {
    id: 'anika-passport',
    fileName: 'passport-anika.jpg',
    owner: 'Anika Patel',
    scan: passport({ surname: 'PATEL', givenNames: 'ANIKA', number: 'U33001845', nationality: 'UTO', birth: '950118', sex: 'F', expiry: '320302' }, true),
  },
]

export const SAMPLE_DOCUMENTS: Readonly<Record<string, SampleDocument>> = Object.freeze(
  Object.fromEntries(LIST.map((d) => [d.id, d])),
)

/** What each demo customer can send from the chat. Keyed by application reference. */
export const CHAT_UPLOADS: Readonly<Record<string, ReadonlyArray<{ label: string; ids: string[] }>>> = {
  'BVS-10234': [
    { label: 'Passport', ids: ['aisha-passport'] },
    { label: 'Visa copy', ids: ['aisha-visa'] },
    { label: 'Emirates ID', ids: ['aisha-eid'] },
    { label: 'All three at once', ids: ['aisha-passport', 'aisha-visa', 'aisha-eid'] },
    { label: 'My old (expired) passport', ids: ['aisha-old-passport'] },
  ],
}
