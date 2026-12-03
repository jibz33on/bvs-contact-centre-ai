// Passport machine-readable zone (MRZ), ICAO 9303 TD3 format: two lines of 44 characters.
// Check digits catch misreads and typos. They do NOT prove a passport is genuine.

const WEIGHTS = [7, 3, 1]
const LINE_LENGTH = 44

function charValue(char: string): number {
  if (char === '<') return 0
  if (/\d/.test(char)) return Number(char)
  return char.charCodeAt(0) - 55 // A=10 … Z=35
}

export function checkDigit(value: string): number {
  let total = 0
  for (let i = 0; i < value.length; i++) total += charValue(value[i]) * WEIGHTS[i % 3]
  return total % 10
}

const digitOk = (value: string, digit: string) => checkDigit(value) === Number(digit)

/** Returns the names of the parts whose check digit fails; empty means valid. */
export function mrzProblems(line2: string): string[] {
  if (line2.length !== LINE_LENGTH) return ['line length']
  const number = line2.slice(0, 9)
  const birth = line2.slice(13, 19)
  const expiry = line2.slice(21, 27)
  const personal = line2.slice(28, 42)
  const composite = line2.slice(0, 10) + line2.slice(13, 20) + line2.slice(21, 43)

  const problems: string[] = []
  if (!digitOk(number, line2[9])) problems.push('passport number')
  if (!digitOk(birth, line2[19])) problems.push('date of birth')
  if (!digitOk(expiry, line2[27])) problems.push('expiry date')
  if (!digitOk(personal, line2[42])) problems.push('personal number')
  if (!digitOk(composite, line2[43])) problems.push('whole line')
  return problems
}

export interface MrzPerson {
  surname: string
  givenNames: string
  number: string
  nationality: string
  /** YYMMDD */
  birth: string
  sex: 'F' | 'M'
  /** YYMMDD */
  expiry: string
  /** For the "bad scan" sample only: corrupts one check digit. */
  breakCheckDigit?: boolean
}

export function buildPassportMrz(p: MrzPerson): [string, string] {
  const line1 = `P<${p.nationality}${p.surname}<<${p.givenNames.replace(/ /g, '<')}`.padEnd(LINE_LENGTH, '<').slice(0, LINE_LENGTH)
  const withDigit = (value: string) => value + checkDigit(value)
  const number = withDigit(p.number.padEnd(9, '<'))
  const birth = withDigit(p.birth)
  const expiry = withDigit(p.expiry)
  const personal = withDigit('<'.repeat(14))
  const body = number + p.nationality + birth + p.sex + expiry + personal
  let line2 = body + checkDigit(number + birth + expiry + personal)
  if (p.breakCheckDigit) {
    const broken = (Number(line2[19]) + 3) % 10
    line2 = line2.slice(0, 19) + broken + line2.slice(20)
  }
  return [line1, line2]
}
