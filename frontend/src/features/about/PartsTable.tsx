import { PARTS } from './content'

/** Each part of the system and what it runs on. */
export function PartsTable() {
  return (
    <div className="table-wrap">
      <table className="table parts-table">
        <thead>
          <tr>
            <th scope="col">Part</th>
            <th scope="col">What it uses</th>
          </tr>
        </thead>
        <tbody>
          {PARTS.map((part) => (
            <tr key={part.name}>
              <th scope="row">{part.name}</th>
              <td>{part.uses}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
