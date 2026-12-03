import { formatDate } from '../../lib/dates'
import type { ExtractedDocument } from '../../store/types'

/** A drawn stand-in for the uploaded image. The demo never uses real document images. */
export function Specimen({ scan }: { scan: ExtractedDocument }) {
  const f = scan.fields
  const show = (value?: string | null, isDate = false) => (value ? (isDate ? formatDate(value) : value) : '▒▒▒▒▒▒')
  return (
    <figure className="specimen" aria-label={`Synthetic ${scan.type.toLowerCase()} image`}>
      <div className="specimen-head">
        <span>{scan.type.toUpperCase()}</span>
        <span>UTOPIA</span>
      </div>
      <div className="specimen-body">
        <div className="specimen-photo" aria-hidden="true" />
        <dl>
          <dt>Name</dt>
          <dd>{show(f.name?.value)}</dd>
          <dt>No.</dt>
          <dd>{show(f.documentNumber?.value)}</dd>
          {f.dateOfBirth && (
            <>
              <dt>Born</dt>
              <dd>{show(f.dateOfBirth.value, true)}</dd>
            </>
          )}
          <dt>Expires</dt>
          <dd>{show(f.expiry?.value, true)}</dd>
        </dl>
      </div>
      {scan.mrz && (
        <pre className="specimen-mrz">
          {scan.mrz[0]}
          {'\n'}
          {scan.mrz[1]}
        </pre>
      )}
      <figcaption className="specimen-mark">SYNTHETIC SPECIMEN</figcaption>
    </figure>
  )
}
