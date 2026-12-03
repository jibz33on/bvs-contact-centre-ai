// Synthetic customers for the demo. All names and numbers are made up.
import type { Application } from '../store/types'

export const APPLICATION_STEPS = ['Submitted', 'Documents', 'In review', 'Decision'] as const

const LIST: Application[] = [
  {
    ref: 'BVS-10234',
    name: 'Aisha Khan',
    service: 'Residence visa',
    status: 'In review',
    step: 2,
    blocker: 'passport copy',
    email: 'a•••@example.com',
    phone: '+971 5• ••• ••12',
    daysOpen: 14,
    previousContacts: 2,
  },
  {
    ref: 'BVS-10102',
    name: 'Omar Haddad',
    service: 'Visit visa',
    status: 'Approved',
    step: 3,
    email: 'o•••@example.com',
    phone: '+971 5• ••• ••48',
    previousContacts: 1,
  },
  {
    ref: 'BVS-10198',
    name: 'Rahul Menon',
    service: 'Degree attestation',
    status: 'Appointment booked',
    step: 1,
    appointment: 'Tue 8 Dec, 10:00',
    email: 'r•••@example.com',
    phone: '+971 5• ••• ••07',
    previousContacts: 3,
  },
  {
    ref: 'BVS-10177',
    name: 'Maria Santos',
    service: 'Document attestation',
    status: 'Documents required',
    step: 1,
    blocker: 'valid passport',
    email: 'm•••@example.com',
    phone: '+971 5• ••• ••90',
    previousContacts: 1,
  },
  {
    ref: 'BVS-10311',
    name: 'Yusuf Rahman',
    service: 'Visit visa',
    status: 'Awaiting embassy decision',
    step: 2,
    travelDate: 'Sat 5 Dec',
    email: 'y•••@example.com',
    phone: '+971 5• ••• ••33',
    previousContacts: 0,
  },
  {
    ref: 'BVS-10155',
    name: 'Li Wei',
    service: 'Visit visa',
    status: 'In review',
    step: 2,
    email: 'l•••@example.com',
    phone: '+971 5• ••• ••61',
    previousContacts: 2,
  },
  {
    ref: 'BVS-10090',
    name: 'Fatima Noor',
    service: 'Emirates ID renewal',
    status: 'Biometrics booked',
    step: 1,
    email: 'f•••@example.com',
    phone: '+971 5• ••• ••25',
    previousContacts: 1,
  },
  {
    ref: 'BVS-10031',
    name: 'Sara Ali',
    service: 'Residence visa',
    status: 'Refund pending',
    step: 3,
    email: 's•••@example.com',
    phone: '+971 5• ••• ••74',
    previousContacts: 4,
  },
]

export const APPLICATIONS: Readonly<Record<string, Application>> = Object.freeze(
  Object.fromEntries(LIST.map((app) => [app.ref, app])),
)

export function findApplication(ref: string): Application | undefined {
  return APPLICATIONS[ref]
}
